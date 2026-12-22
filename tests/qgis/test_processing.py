"""Integration acceptance of the real Processing algorithms on synthetic inputs."""

import sqlite3
import weakref
from pathlib import Path

import pytest
from qgis.core import (
    QgsApplication,
    QgsFeature,
    QgsFeatureRequest,
    QgsGeometry,
    QgsProcessingContext,
    QgsProcessingException,
    QgsProcessingFeedback,
    QgsProcessingOutputLayerDefinition,
    QgsProject,
    QgsSymbolLayer,
    QgsVectorFileWriter,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QMetaType

EXPECTED_LAYERS = {
    "rw_priority",
    "priority_table",
    "events",
    "validation_issues",
    "access_by_rw",
    "access_routes",
    "safe_points",
    "roads",
    "kelurahan_boundary",
    "sources",
    "run_info",
}


def run_pipeline(inputs, path):
    import processing

    context = QgsProcessingContext()
    result = processing.run(
        "kmflood:run_pipeline",
        {**inputs, "OUTPUT_GPKG": str(path)},
        context=context,
        feedback=QgsProcessingFeedback(),
    )
    assert Path(result["OUTPUT_GPKG"]).is_file()
    return result


def test_all_seven_algorithm_ids_are_registered():
    provider = QgsApplication.processingRegistry().providerById("kmflood")
    assert {algorithm.name() for algorithm in provider.algorithms()} == {
        "import_validate",
        "test_access",
        "compute_priority",
        "export_package",
        "run_pipeline",
        "merge_corridor",
        "run_corridor",
    }


def test_pipeline_package_schema_styles_and_claims(synthetic_inputs, tmp_path):
    path = tmp_path / "testville.gpkg"
    run_pipeline(synthetic_inputs, path)
    with sqlite3.connect(path) as connection:
        layers = {row[0] for row in connection.execute("SELECT table_name FROM gpkg_contents")}
        assert EXPECTED_LAYERS <= layers
        assert connection.execute("SELECT count(*) FROM events").fetchone()[0] == 8
        assert connection.execute("SELECT count(*) FROM priority_table").fetchone()[0] == 5
        assert connection.execute("SELECT count(*) FROM access_by_rw").fetchone()[0] == 12
        classes = dict(connection.execute("SELECT rw_no,priority_class FROM rw_priority"))
        assert classes == {1: "HIGH", 2: "MEDIUM", 3: "VERIFY", 4: "NO_RECORD"}
        assert (
            connection.execute(
                "SELECT count(*) FROM events WHERE duplicate_of IS NOT NULL"
            ).fetchone()[0]
            == 1
        )
        styles = {
            row[0]
            for row in connection.execute(
                "SELECT f_table_name FROM layer_styles WHERE useAsDefault=1"
            )
        }
        assert {
            "rw_priority",
            "access_routes",
            "safe_points",
            "roads",
            "kelurahan_boundary",
        } <= styles
        assert (
            connection.execute("SELECT class_reason FROM rw_priority WHERE rw_no=4")
            .fetchone()[0]
            .startswith("No recorded event")
        )
    layer = QgsVectorLayer(f"{path}|layername=events", "events", "ogr")
    assert layer.fields().field("event_date").type() == QMetaType.Type.QDate
    assert layer.fields().field("rw_no").type() in {QMetaType.Type.Int, QMetaType.Type.LongLong}
    priority = QgsVectorLayer(f"{path}|layername=rw_priority", "priority", "ogr")
    assert priority.crs().authid() == "EPSG:32748"
    assert priority.renderer().type() == "categorizedSymbol"
    assert all(feature.geometry().isGeosValid() for feature in priority.getFeatures())


def test_missing_evidence_produces_unknown(synthetic_inputs, tmp_path):
    inputs = {**synthetic_inputs}
    inputs.pop("SAFE_POINTS")
    inputs.pop("CLOSURES_CSV")
    path = tmp_path / "unknown.gpkg"
    run_pipeline(inputs, path)
    with sqlite3.connect(path) as connection:
        assert {
            row[0] for row in connection.execute("SELECT DISTINCT access_status FROM access_by_rw")
        } == {"UNKNOWN"}
        assert connection.execute("SELECT count(*) FROM access_routes").fetchone()[0] == 0
        assert {
            row[0]
            for row in connection.execute("SELECT DISTINCT needs_field_check FROM rw_priority")
        } == {"Y"}


@pytest.mark.parametrize("execution_mode", ["context_transfer", "gui_worker"])
def test_gui_completion_loads_final_package_with_default_priority_style(
    synthetic_inputs, tmp_path, execution_mode
):
    import gc

    import processing
    from processing.gui.Postprocessing import handleAlgorithmResults
    from qgis.core import QgsProcessingAlgRunnerTask
    from qgis.PyQt.QtCore import QEventLoop, QTimer

    project = QgsProject()
    feedback = QgsProcessingFeedback()
    parameters = {**synthetic_inputs, "OUTPUT_GPKG": str(tmp_path / "gui-final.gpkg")}
    algorithm = QgsApplication.processingRegistry().algorithmById("kmflood:run_pipeline")

    def execute_with_temporary_context():
        execution_context = QgsProcessingContext()
        execution_context.setProject(project)
        if execution_mode == "gui_worker":
            # AlgorithmDialog uses this background task, whose processAlgorithm
            # receives a temporary SIP context wrapper on the worker thread.
            loop = QEventLoop()
            timer = QTimer()
            timer.setSingleShot(True)
            timer.timeout.connect(loop.quit)
            outcome = {}

            def finished(successful, results):
                outcome["success"] = successful
                loop.quit()

            task = QgsProcessingAlgRunnerTask(algorithm, parameters, execution_context, feedback)
            task.executed.connect(finished)
            QgsApplication.taskManager().addTask(task)
            timer.start(20000)
            loop.exec()
            timer.stop()
            assert outcome.get("success"), feedback.textLog()
        else:
            processing.run(algorithm, parameters, context=execution_context, feedback=feedback)
        completion_context = QgsProcessingContext()
        completion_context.setProject(project)
        completion_context.takeResultsFrom(execution_context)
        # Keep only the C++ completion results, not the execution wrapper or its
        # arbitrary Python attributes. Real GUI worker contexts are temporary.
        return completion_context

    context = execute_with_temporary_context()
    # No test reference to callbacks or the original context may keep them alive.
    gc.collect()
    try:
        assert handleAlgorithmResults(algorithm, context, feedback, parameters)
        layers = {layer.name(): layer for layer in project.mapLayers().values()}
        assert set(layers) == EXPECTED_LAYERS
        priority = layers["rw_priority"]
        assert priority.source() == f"{parameters['OUTPUT_GPKG']}|layername=rw_priority"
        assert priority.renderer().type() == "categorizedSymbol"
        assert {category.value() for category in priority.renderer().categories()} == {
            "HIGH",
            "MEDIUM",
            "VERIFY",
            "NO_RECORD",
        }
        assert priority.labelsEnabled()
        for name in ("safe_points", "access_routes"):
            assert layers[name].renderer().type() == "categorizedSymbol"
        # These two defaults intentionally use a single symbol. Check their
        # appearance so a random Processing symbol cannot pass as a valid style.
        roads_symbol = layers["roads"].renderer().symbol()
        assert roads_symbol.color().name() == "#bdbdbd"
        assert roads_symbol.width() == pytest.approx(0.15)
        boundary_symbol = layers["kelurahan_boundary"].renderer().symbol().symbolLayer(0)
        assert boundary_symbol.strokeColor().name() == "#252525"
        assert boundary_symbol.strokeWidth() == pytest.approx(0.8)
        log = feedback.textLog()
        for name in ("rw_priority", "access_routes", "safe_points", "roads", "kelurahan_boundary"):
            assert f"postProcessLayer({name})" in log
            assert f"restored {name} style" in log
        assert "Could not load embedded" not in log
    finally:
        project.removeAllMapLayers()


def test_pipeline_is_deterministic_except_run_identity(synthetic_inputs, tmp_path):
    paths = [tmp_path / "first.gpkg", tmp_path / "second.gpkg"]
    for path in paths:
        run_pipeline(synthetic_inputs, path)
    with sqlite3.connect(paths[0]) as first, sqlite3.connect(paths[1]) as second:
        for table in ("events", "validation_issues", "priority_table", "access_by_rw"):
            fields = [
                row[1]
                for row in first.execute(f'PRAGMA table_info("{table}")')
                if row[1] not in {"fid", "run_id"}
            ]
            columns = ",".join(f'"{field}"' for field in fields)
            query = f'SELECT {columns} FROM "{table}" ORDER BY fid'
            assert first.execute(query).fetchall() == second.execute(query).fetchall()


def test_existing_package_requires_explicit_overwrite(synthetic_inputs, tmp_path):
    from qgis.core import QgsProcessingException

    path = tmp_path / "protected.gpkg"
    run_pipeline(synthetic_inputs, path)
    original = path.read_bytes()
    with pytest.raises(QgsProcessingException, match="exist"):
        run_pipeline(synthetic_inputs, path)
    assert path.read_bytes() == original


def _renamed_package(layer, kelurahan, score_shift, path):
    """Write a copy of a rw_priority layer under another kelurahan name as a result package."""
    copy = layer.materialize(QgsFeatureRequest())
    kelurahan_index = copy.fields().indexOf("kelurahan")
    score_index = copy.fields().indexOf("final_score")
    copy.startEditing()
    for feature in copy.getFeatures():
        copy.changeAttributeValue(feature.id(), kelurahan_index, kelurahan)
        copy.changeAttributeValue(
            feature.id(), score_index, (feature["final_score"] or 0) + score_shift
        )
    assert copy.commitChanges()
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName, options.layerName = "GPKG", "rw_priority"
    error = QgsVectorFileWriter.writeAsVectorFormatV3(
        copy, str(path), QgsProject.instance().transformContext(), options
    )
    assert error[0] == QgsVectorFileWriter.WriterError.NoError, error
    return path


def test_merge_corridor_ranks_all_kelurahan_by_final_score(synthetic_inputs, tmp_path):
    import processing

    path = tmp_path / "testville.gpkg"
    run_pipeline(synthetic_inputs, path)
    first = QgsVectorLayer(f"{path}|layername=rw_priority", "testville", "ogr")
    other = _renamed_package(first, "OTHERVILLE", 0.05, tmp_path / "otherville.gpkg")

    result = processing.run(
        "kmflood:merge_corridor",
        {"RESULTS": [str(path), str(other)], "OUTPUT": str(tmp_path / "corridor.gpkg")},
        context=QgsProcessingContext(),
        feedback=QgsProcessingFeedback(),
    )

    merged = QgsVectorLayer(result["OUTPUT"], "corridor", "ogr")
    rows = sorted(merged.getFeatures(), key=lambda feature: feature["corridor_rank"])
    assert len(rows) == 2 * first.featureCount()
    assert [feature["corridor_rank"] for feature in rows] == list(range(1, len(rows) + 1))
    scores = [feature["final_score"] for feature in rows]
    assert scores == sorted(scores, reverse=True)
    assert rows[0]["kelurahan"] == "OTHERVILLE"
    rank_field = merged.fields().field("corridor_rank")
    assert rank_field.type() in (QMetaType.Type.Int, QMetaType.Type.LongLong)

    def names(layer):
        return [name for name in layer.fields().names() if name != "fid"]

    assert names(merged) == ["corridor_rank", *names(first)]


def test_merged_layer_loads_in_the_final_score_style_with_the_class_style_one_click_away(
    synthetic_inputs, tmp_path
):
    import processing

    from km_flood_priority.algorithms.merge_corridor import (
        CLASS_STYLE_NAME,
        SCORE_STYLE_NAME,
        apply_corridor_styles,
    )

    path = tmp_path / "testville.gpkg"
    run_pipeline(synthetic_inputs, path)
    result = processing.run(
        "kmflood:merge_corridor",
        {"RESULTS": [str(path)], "OUTPUT": str(tmp_path / "corridor.gpkg")},
        context=QgsProcessingContext(),
        feedback=QgsProcessingFeedback(),
    )
    layer = QgsVectorLayer(result["OUTPUT"], "corridor", "ogr")

    apply_corridor_styles(layer)

    styles = layer.styleManager()
    assert styles.currentStyle() == SCORE_STYLE_NAME
    assert set(styles.styles()) == {CLASS_STYLE_NAME, SCORE_STYLE_NAME}
    renderer = layer.renderer()
    assert renderer.type() == "graduatedSymbol"
    assert renderer.classAttribute() == "final_score"
    ranges = renderer.ranges()  # symbol() points into this list, so keep it alive
    assert ranges[0].lowerValue() == 0 and ranges[-1].upperValue() == 1
    outline = ranges[-1].symbol().symbolLayer(1)
    enabled = outline.dataDefinedProperties().property(QgsSymbolLayer.PropertyLayerEnabled)
    assert "'HIGH', 'MEDIUM'" in enabled.expressionString()
    assert "corridor_rank" in layer.labeling().settings().fieldName
    assert styles.setCurrentStyle(CLASS_STYLE_NAME)
    assert layer.renderer().type() == "categorizedSymbol"
    assert layer.renderer().classAttribute() == "priority_class"
    assert "rw_label" in layer.labeling().settings().fieldName


def test_merge_corridor_clips_and_names_the_river(synthetic_inputs, tmp_path):
    import processing

    path = tmp_path / "testville.gpkg"
    run_pipeline(synthetic_inputs, path)
    river = QgsVectorLayer("LineString?crs=EPSG:32748&field=name:string", "river", "memory")
    for wkt in (
        "LineString (499000 9300050, 501500 9300050)",  # crosses the synthetic RW
        "LineString (530000 9330000, 531000 9330000)",  # 30 km away
    ):
        feature = QgsFeature(river.fields())
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        assert river.dataProvider().addFeatures([feature])[0]

    result = processing.run(
        "kmflood:merge_corridor",
        {
            "RESULTS": [str(path)],
            "RIVER": river,
            "OUTPUT": str(tmp_path / "corridor.gpkg"),
            "OUTPUT_RIVER": str(tmp_path / "river.gpkg"),
        },
        context=QgsProcessingContext(),
        feedback=QgsProcessingFeedback(),
    )

    kept = list(QgsVectorLayer(result["OUTPUT_RIVER"], "kept", "ogr").getFeatures())
    assert [feature["name"] for feature in kept] == ["Kali Ciliwung"]
    corridor = QgsVectorLayer(result["OUTPUT"], "corridor", "ogr").extent()
    corridor.grow(1000)
    assert corridor.contains(kept[0].geometry().boundingBox())


def _synthetic_river():
    river = QgsVectorLayer("LineString?crs=EPSG:32748&field=name:string", "river", "memory")
    feature = QgsFeature(river.fields())
    feature.setGeometry(QgsGeometry.fromWkt("LineString (499000 9300050, 501500 9300050)"))
    assert river.dataProvider().addFeatures([feature])[0]
    return river


def test_merge_outputs_carry_their_styles_and_a_blank_river_output_still_writes(
    synthetic_inputs, tmp_path
):
    """A batch row leaves River output blank; reopening the files must still show both maps."""
    import processing

    from km_flood_priority.algorithms.merge_corridor import CLASS_STYLE_NAME, SCORE_STYLE_NAME

    path = tmp_path / "testville.gpkg"
    run_pipeline(synthetic_inputs, path)
    output = tmp_path / "corridor.gpkg"
    result = processing.run(
        "kmflood:merge_corridor",
        {
            "RESULTS": [str(path)],
            "RIVER": _synthetic_river(),
            "OUTPUT": str(output),
            "OUTPUT_RIVER": QgsProcessingOutputLayerDefinition(""),
        },
        context=QgsProcessingContext(),
        feedback=QgsProcessingFeedback(),
    )

    river_path = tmp_path / "corridor_river.gpkg"
    assert Path(result["OUTPUT_RIVER"].split("|")[0]) == river_path
    with sqlite3.connect(output) as connection:
        stored = dict(connection.execute("SELECT styleName, useAsDefault FROM layer_styles"))
    assert stored == {SCORE_STYLE_NAME: 1, CLASS_STYLE_NAME: 0}
    reopened = QgsVectorLayer(str(output), "reopened", "ogr")
    assert reopened.renderer().type() == "graduatedSymbol"
    assert reopened.renderer().classAttribute() == "final_score"
    river = QgsVectorLayer(str(river_path), "river", "ogr")
    assert [feature["name"] for feature in river.getFeatures()] == ["Kali Ciliwung"]
    symbol = river.renderer().symbol()
    assert "#1565c0" in [layer.color().name() for layer in symbol.symbolLayers()]
    del symbol, reopened, river


def test_river_loads_named_over_the_corridor_and_styled():
    from km_flood_priority.algorithms.merge_corridor import (
        MergeCorridorAlgorithm,
        apply_river_style,
    )

    context = QgsProcessingContext()
    context.setProject(QgsProject.instance())
    for key in ("corridor", "river"):
        context.addLayerToLoadOnCompletion(
            key, QgsProcessingContext.LayerDetails(key, QgsProject.instance(), key)
        )

    MergeCorridorAlgorithm.load_styled(context, "corridor", "corridor_priority", 1, len)
    MergeCorridorAlgorithm.load_styled(context, "river", "Kali Ciliwung", 2, apply_river_style)

    corridor = context.layerToLoadOnCompletionDetails("corridor")
    river = context.layerToLoadOnCompletionDetails("river")
    assert (river.name, river.forceName) == ("Kali Ciliwung", True)
    assert river.layerSortKey > corridor.layerSortKey
    line = QgsVectorLayer("LineString?crs=EPSG:32748&field=name:string", "line", "memory")
    apply_river_style(line)
    assert line.labelsEnabled() and line.labeling().settings().fieldName == "name"
    assert line.renderer().symbol().color().name() == "#ffffff"  # casing under the blue core


def test_merge_corridor_refuses_the_same_kelurahan_twice(synthetic_inputs, tmp_path):
    import processing

    path = tmp_path / "testville.gpkg"
    run_pipeline(synthetic_inputs, path)

    with pytest.raises(QgsProcessingException, match="appears in more than one input"):
        processing.run(
            "kmflood:merge_corridor",
            {"RESULTS": [str(path), str(path)], "OUTPUT": "memory:"},
            context=QgsProcessingContext(),
            feedback=QgsProcessingFeedback(),
        )


def test_a_refused_run_closes_the_layers_it_opened(synthetic_inputs, tmp_path, monkeypatch):
    """A layer kept alive by the exception would crash QGIS when it exits."""
    import processing

    from km_flood_priority.algorithms import merge_corridor

    path = tmp_path / "testville.gpkg"
    run_pipeline(synthetic_inputs, path)
    opened = []
    open_result = merge_corridor.rw_priority_layer

    def tracked(source):
        layer = open_result(source)
        opened.append(weakref.ref(layer))
        return layer

    monkeypatch.setattr(merge_corridor, "rw_priority_layer", tracked)
    with pytest.raises(QgsProcessingException, match="appears in more than one input"):
        processing.run(
            "kmflood:merge_corridor",
            {"RESULTS": [str(path), str(path)], "OUTPUT": "memory:"},
            context=QgsProcessingContext(),
            feedback=QgsProcessingFeedback(),
        )

    assert len(opened) == 2
    assert all(layer() is None for layer in opened)


def test_merge_corridor_rejects_a_file_without_rw_priority(tmp_path):
    import processing

    stray = tmp_path / "stray.gpkg"
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName, options.layerName = "GPKG", "roads"
    layer = QgsVectorLayer("LineString?crs=EPSG:32748", "roads", "memory")
    assert (
        QgsVectorFileWriter.writeAsVectorFormatV3(
            layer, str(stray), QgsProject.instance().transformContext(), options
        )[0]
        == QgsVectorFileWriter.WriterError.NoError
    )

    with pytest.raises(QgsProcessingException, match="has no rw_priority layer"):
        processing.run(
            "kmflood:merge_corridor",
            {"RESULTS": [str(stray)], "OUTPUT": "memory:"},
            context=QgsProcessingContext(),
            feedback=QgsProcessingFeedback(),
        )


def _write_layers(path, layers):
    for index, (name, layer) in enumerate(layers.items()):
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName, options.layerName = "GPKG", name
        options.actionOnExistingFile = (
            QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile
            if index == 0
            else QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
        )
        error = QgsVectorFileWriter.writeAsVectorFormatV3(
            layer, str(path), QgsProject.instance().transformContext(), options
        )
        assert error[0] == QgsVectorFileWriter.WriterError.NoError, error


def _kelurahan_folder(inputs, root, kelurahan):
    """Lay out one kelurahan the way run_corridor.py prepares it, renamed to kelurahan."""
    folder = root / kelurahan.lower()
    for sub in ("processed", "clean"):
        (folder / sub).mkdir(parents=True)
    boundary = QgsVectorLayer(
        "Polygon?crs=EPSG:32748&field=wadmkd:string&field=wadmkc:string", "boundary", "memory"
    )
    feature = QgsFeature(boundary.fields())
    feature.setAttributes([kelurahan, "TEST DISTRICT"])
    feature.setGeometry(next(inputs["KELURAHAN_BOUNDARY"].getFeatures()).geometry())
    assert boundary.dataProvider().addFeatures([feature])[0]
    _write_layers(
        folder / "processed/inputs.gpkg",
        {
            "rw": inputs["RW_LAYER"],
            "roads": inputs["ROADS"],
            "safe_points": inputs["SAFE_POINTS"],
            "kelurahan_boundary": boundary,
        },
    )
    events = Path(inputs["EVENTS_CSV"]).read_text(encoding="utf-8")
    (folder / "processed/events_all.csv").write_text(
        events.replace("TESTVILLE", kelurahan), encoding="utf-8"
    )
    (folder / "clean/sources.csv").write_text(
        Path(inputs["SOURCES_CSV"]).read_text(encoding="utf-8"), encoding="utf-8"
    )
    rows = "".join(f"{number},0.5,0.5,0\n" for number in range(1, 5))
    (folder / "processed/factors.csv").write_text(
        "rw_no,share_low,flood_prone_share,embankment_share\n" + rows, encoding="utf-8"
    )
    return folder


def test_run_corridor_runs_every_kelurahan_and_loads_only_the_merged_map(
    synthetic_inputs, tmp_path
):
    corridor = tmp_path / "corridor"
    for kelurahan in ("TESTVILLE", "OTHERVILLE"):
        _kelurahan_folder(synthetic_inputs, corridor, kelurahan)
    (corridor / "ppid").mkdir()  # a data folder without pipeline inputs is skipped
    project = QgsProject.instance()
    context = QgsProcessingContext()
    context.setProject(project)
    algorithm = QgsApplication.processingRegistry().createAlgorithmById("kmflood:run_corridor")

    results, ok = algorithm.run(
        {
            "CORRIDOR_FOLDER": str(corridor),
            "RIVER": _synthetic_river(),
            "RESULTS_FOLDER": str(tmp_path / "results"),
            "OUTPUT": QgsProcessingOutputLayerDefinition(str(tmp_path / "corridor.gpkg"), project),
            "OUTPUT_RIVER": QgsProcessingOutputLayerDefinition(
                str(tmp_path / "river.gpkg"), project
            ),
        },
        context,
        QgsProcessingFeedback(),
    )

    assert ok
    assert sorted(path.name for path in (tmp_path / "results").glob("*.gpkg")) == [
        "otherville.gpkg",
        "testville.gpkg",
    ]
    merged = QgsVectorLayer(results["OUTPUT"], "merged", "ogr")
    rows = list(merged.getFeatures())
    assert {row["kelurahan"] for row in rows} == {"TESTVILLE", "OTHERVILLE"}
    assert sorted(row["corridor_rank"] for row in rows) == list(range(1, len(rows) + 1))
    loading = context.layersToLoadOnCompletion()
    assert sorted(details.name for details in loading.values()) == [
        "Kali Ciliwung",
        "corridor_priority",
    ]
    del merged, rows


def test_run_corridor_explains_a_wrong_folder(tmp_path):
    import processing

    with pytest.raises(QgsProcessingException, match="no kelurahan folder"):
        processing.run(
            "kmflood:run_corridor",
            {
                "CORRIDOR_FOLDER": str(tmp_path),
                "RESULTS_FOLDER": str(tmp_path / "results"),
                "OUTPUT": str(tmp_path / "corridor.gpkg"),
            },
            context=QgsProcessingContext(),
            feedback=QgsProcessingFeedback(),
        )


def test_run_corridor_names_a_missing_kelurahan_file(tmp_path):
    from km_flood_priority.algorithms.run_corridor import kelurahan_folders

    (tmp_path / "gedong/processed").mkdir(parents=True)
    (tmp_path / "gedong/processed/inputs.gpkg").write_bytes(b"")
    with pytest.raises(QgsProcessingException, match="gedong is missing processed/events_all.csv"):
        kelurahan_folders(tmp_path)


def _folder_parameters(folder, kelurahan):
    """The pipeline row run_corridor.py would fill in for one prepared kelurahan folder."""
    inputs = folder / "processed/inputs.gpkg"
    return {
        "RW_LAYER": f"{inputs}|layername=rw",
        "RW_FIELD": "wadmrw",
        "ROADS": f"{inputs}|layername=roads",
        "SAFE_POINTS": f"{inputs}|layername=safe_points",
        "KELURAHAN_BOUNDARY": f"{inputs}|layername=kelurahan_boundary",
        "EVENTS_CSV": str(folder / "processed/events_all.csv"),
        "SOURCES_CSV": str(folder / "clean/sources.csv"),
        "FACTORS_CSV": str(folder / "processed/factors.csv"),
        "KELURAHAN": kelurahan,
        "KECAMATAN": "TEST DISTRICT",
        "OVERWRITE": True,
    }


def test_pipeline_batch_rows_grow_one_styled_corridor_map(synthetic_inputs, tmp_path):
    """Plugins → Run full pipeline → Run as Batch Process, one row per kelurahan."""
    import processing
    from processing.gui.Postprocessing import handleAlgorithmResults

    from km_flood_priority.algorithms.merge_corridor import CLASS_STYLE_NAME, SCORE_STYLE_NAME

    folders = {
        name: _kelurahan_folder(synthetic_inputs, tmp_path / "corridor", name)
        for name in ("TESTVILLE", "OTHERVILLE")
    }
    corridor = tmp_path / "corridor_map.gpkg"
    project = QgsProject()
    algorithm = QgsApplication.processingRegistry().algorithmById("kmflood:run_pipeline")
    rows = [("TESTVILLE", True), ("OTHERVILLE", False), ("TESTVILLE", False)]
    for index, (kelurahan, with_river) in enumerate(rows):
        parameters = {
            **_folder_parameters(folders[kelurahan], kelurahan),
            "OUTPUT_GPKG": str(tmp_path / f"row{index}.gpkg"),
            "CORRIDOR_GPKG": str(corridor),
        }
        if with_river:
            parameters["RIVER"] = _synthetic_river()
        context = QgsProcessingContext()
        context.setProject(project)
        feedback = QgsProcessingFeedback()
        result = processing.run(algorithm, parameters, context=context, feedback=feedback)
        assert result["CORRIDOR_GPKG"] == str(corridor)
        assert handleAlgorithmResults(algorithm, context, feedback, parameters)

    layers = sorted(project.mapLayers().values(), key=lambda layer: layer.name())
    assert [layer.name() for layer in layers] == [
        "Kali Ciliwung",
        "OpenStreetMap",
        "corridor_priority",
    ]
    river, basemap, ranking = layers
    assert basemap.providerType() == "wms" and "tile.openstreetmap.org" in basemap.source()
    features = list(ranking.getFeatures())
    per_kelurahan = len(features) // 2
    assert per_kelurahan > 0
    assert sorted(feature["kelurahan"] for feature in features) == (
        ["OTHERVILLE"] * per_kelurahan + ["TESTVILLE"] * per_kelurahan
    )
    assert sorted(feature["corridor_rank"] for feature in features) == list(
        range(1, len(features) + 1)
    )
    assert ranking.styleManager().currentStyle() == SCORE_STYLE_NAME
    assert CLASS_STYLE_NAME in ranking.styleManager().styles()
    assert ranking.renderer().type() == "graduatedSymbol"
    assert ranking.renderer().classAttribute() == "final_score"
    assert [feature["name"] for feature in river.getFeatures()] == ["Kali Ciliwung"]
    tree = [node.layer().name() for node in project.layerTreeRoot().findLayers()]
    assert tree == ["Kali Ciliwung", "corridor_priority", "OpenStreetMap"]  # top draws last
    with sqlite3.connect(corridor) as connection:
        stored = sorted(
            connection.execute("SELECT f_table_name, styleName, useAsDefault FROM layer_styles")
        )
    assert stored == [
        ("corridor_priority", SCORE_STYLE_NAME, 1),
        ("corridor_priority", CLASS_STYLE_NAME, 0),
        ("kali_ciliwung", "Kali Ciliwung", 1),
    ]
    del features, river, basemap, ranking, layers
    project.clear()


def test_pipeline_refuses_a_corridor_map_from_another_version(synthetic_inputs, tmp_path):
    import processing

    corridor = tmp_path / "corridor_map.gpkg"
    stale = QgsVectorLayer("Polygon?crs=EPSG:32748&field=rank:integer", "stale", "memory")
    _write_layers(corridor, {"corridor_priority": stale})

    with pytest.raises(QgsProcessingException, match="another plugin version"):
        processing.run(
            "kmflood:run_pipeline",
            {
                **synthetic_inputs,
                "OUTPUT_GPKG": str(tmp_path / "row.gpkg"),
                "CORRIDOR_GPKG": str(corridor),
            },
            context=QgsProcessingContext(),
            feedback=QgsProcessingFeedback(),
        )


def test_corridor_map_without_basemap_loads_only_its_two_layers(synthetic_inputs, tmp_path):
    import processing
    from processing.gui.Postprocessing import handleAlgorithmResults

    project = QgsProject()
    context = QgsProcessingContext()
    context.setProject(project)
    feedback = QgsProcessingFeedback()
    algorithm = QgsApplication.processingRegistry().algorithmById("kmflood:run_pipeline")
    parameters = {
        **synthetic_inputs,
        "RIVER": _synthetic_river(),
        "BASEMAP": False,
        "OUTPUT_GPKG": str(tmp_path / "row.gpkg"),
        "CORRIDOR_GPKG": str(tmp_path / "corridor_map.gpkg"),
    }
    processing.run(algorithm, parameters, context=context, feedback=feedback)
    assert handleAlgorithmResults(algorithm, context, feedback, parameters)

    assert sorted(layer.name() for layer in project.mapLayers().values()) == [
        "Kali Ciliwung",
        "corridor_priority",
    ]
    project.clear()
