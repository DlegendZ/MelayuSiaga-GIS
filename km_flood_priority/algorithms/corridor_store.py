"""Keep one corridor map GeoPackage that each pipeline run adds its kelurahan to.

Run the pipeline as a batch, one row per kelurahan, with the same corridor file in every
row. Each row replaces its own kelurahan in the file, re-ranks every RW in it and redraws
the river, so the map grows row by row. The file is updated in place because Windows
cannot replace a GeoPackage that QGIS has open.
"""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from qgis.core import (
    QgsCoordinateTransform,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsProcessingContext,
    QgsProcessingException,
    QgsProject,
    QgsProviderRegistry,
    QgsRasterLayer,
    QgsRectangle,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QMetaType

from ..core.corridor import rank_corridor
from ..qgis_glue.io import value
from ..qgis_glue.styles import STYLE_DIR
from .merge_corridor import (
    CLASS_STYLE_NAME,
    REQUIRED,
    RIVER_MARGIN_M,
    RIVER_NAME,
    RIVER_STYLE,
    SCORE_STYLE_NAME,
    StylePostProcessor,
    apply_corridor_styles,
    apply_river_style,
    clip_river,
    embed_styles,
    river_fields,
    rw_priority_layer,
)
from .merge_corridor import STYLE as SCORE_STYLE

CORRIDOR_LAYER, RIVER_LAYER = "corridor_priority", "kali_ciliwung"
STYLED = "kmflood/styled"  # custom property: keep a style the user changed after loading
# The OpenStreetMap entry QGIS ships under XYZ Tiles; QGIS fetches the tiles when it draws.
BASEMAP_NAME = "OpenStreetMap"
BASEMAP_HOST = "tile.openstreetmap.org"
BASEMAP_SOURCE = (
    "type=xyz&url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png&zmax=19&zmin=0"
)


def layer_uri(path, name):
    return f"{path}|layername={name}"


def open_layer(path, name):
    """Return the named layer of the GeoPackage at path, or None if the file or layer is absent."""
    if not Path(path).is_file():
        return None
    try:
        with closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as db:
            tables = {row[0] for row in db.execute("SELECT table_name FROM gpkg_contents")}
    except sqlite3.Error as error:
        raise QgsProcessingException(f"{path} is not a GeoPackage: {error}") from error
    if name not in tables:
        return None
    layer = QgsVectorLayer(layer_uri(path, name), name, "ogr")
    return layer if layer.isValid() else None


def attribute_names(layer):
    # Each GeoPackage numbers its own fid from 1, so it is never copied between files.
    return [name for name in layer.fields().names() if name.lower() != "fid"]


def read_rows(layer, names, crs, transform_context, skip=()):
    """Return (row, geometry) pairs of layer in crs, leaving out the kelurahan in skip."""
    transform = QgsCoordinateTransform(layer.crs(), crs, transform_context)
    pairs = []
    for feature in layer.getFeatures():
        row = {name: value(feature, name) for name in names}
        if row["kelurahan"] in skip:
            continue
        geometry = feature.geometry()
        geometry.transform(transform)
        geometry.convertToMultiType()
        pairs.append((row, geometry))
    return pairs


def replace_features(path, name, fields, crs, wkb_type, features, transform_context):
    """Make features the whole content of layer name in the GeoPackage at path.

    Returns True when the layer was new, so the caller can store its styles once.
    """
    layer = open_layer(path, name)
    if layer is None:
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName, options.layerName = "GPKG", name
        options.actionOnExistingFile = (
            QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
            if Path(path).is_file()
            else QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile
        )
        writer = QgsVectorFileWriter.create(
            str(path), fields, wkb_type, crs, transform_context, options
        )
        if writer.hasError() != QgsVectorFileWriter.WriterError.NoError:
            raise QgsProcessingException(
                f"Could not create {name} in {path}: {writer.errorMessage()}"
            )
        for feature in features:
            if not writer.addFeature(feature):
                raise QgsProcessingException(f"Could not write {name}: {writer.errorMessage()}")
        del writer  # closes the file
        return True
    provider = layer.dataProvider()
    if not provider.truncate():
        raise QgsProcessingException(f"Could not empty {name} in {path}; is it being edited?")
    copies = []
    for feature in features:
        copy = QgsFeature(layer.fields())
        for field in fields.names():
            copy[field] = feature[field]
        copy.setGeometry(feature.geometry())
        copies.append(copy)
    if copies and not provider.addFeatures(copies)[0]:
        raise QgsProcessingException(f"Could not write {name} in {path}")
    return False


def update_corridor(path, result_gpkg, river, transform_context, feedback):
    """Add the rw_priority layer of one pipeline result to the corridor map at path.

    Rows of the same kelurahan are replaced, every RW is ranked again and, when river is
    given, the river is clipped to 1 km around all RW. Returns the number of ranked RW.
    """
    if Path(path).suffix.lower() != ".gpkg":
        raise QgsProcessingException(f"The corridor map must be a .gpkg file, not {path}")
    fresh = rw_priority_layer(str(result_gpkg))
    names = attribute_names(fresh)
    missing = [name for name in REQUIRED if name not in names]
    if missing:
        raise QgsProcessingException(f"rw_priority lacks {', '.join(missing)}")
    existing = open_layer(path, CORRIDOR_LAYER)
    crs = existing.crs() if existing is not None else fresh.crs()
    added = read_rows(fresh, names, crs, transform_context)
    replaced = {row["kelurahan"] for row, _ in added}
    kept = []
    if existing is not None:
        if attribute_names(existing) != ["corridor_rank", *names]:
            raise QgsProcessingException(
                f"{path} holds a corridor map from another plugin version; "
                "delete it or choose a new file"
            )
        kept = read_rows(existing, names, crs, transform_context, skip=replaced)
        del existing
    pairs = kept + added
    geometries = {(row["kelurahan"], row["rw_no"]): geometry for row, geometry in pairs}
    try:
        ranked = rank_corridor([row for row, _ in pairs])
    except ValueError as error:
        raise QgsProcessingException(str(error)) from error

    fields = QgsFields()
    fields.append(QgsField("corridor_rank", QMetaType.Type.Int))
    for name in names:
        fields.append(fresh.fields().field(name))
    features = []
    for row in ranked:
        feature = QgsFeature(fields)
        feature.setAttributes([row["corridor_rank"], *(row[name] for name in names)])
        feature.setGeometry(geometries[(row["kelurahan"], row["rw_no"])])
        features.append(feature)
    del fresh
    created = replace_features(
        path, CORRIDOR_LAYER, fields, crs, QgsWkbTypes.MultiPolygon, features, transform_context
    )
    if created:
        embed_styles(
            layer_uri(path, CORRIDOR_LAYER),
            [
                (CLASS_STYLE_NAME, STYLE_DIR / "rw_priority.qml", False),
                (SCORE_STYLE_NAME, SCORE_STYLE, True),
            ],
        )
    kelurahan = sorted({row["kelurahan"] or "" for row in ranked})
    top = ranked[0]
    feedback.pushInfo(
        f"Corridor map: {len(ranked)} RW from {len(kelurahan)} kelurahan "
        f"({', '.join(kelurahan)}); rank 1 is {top['kelurahan']} RW {top['rw_no']} "
        f"({top['final_score']})"
    )

    if river is not None:
        extent = QgsRectangle()
        for geometry in geometries.values():
            extent.combineExtentWith(geometry.boundingBox())
        extent.grow(RIVER_MARGIN_M)
        lines = list(clip_river(river, river_fields(), crs, extent, transform_context))
        created = replace_features(
            path,
            RIVER_LAYER,
            river_fields(),
            crs,
            QgsWkbTypes.MultiLineString,
            lines,
            transform_context,
        )
        if created:
            embed_styles(layer_uri(path, RIVER_LAYER), [(RIVER_NAME, RIVER_STYLE, True)])
        if not lines:
            feedback.reportError("The river layer has no line within 1 km of the RW")
        feedback.pushInfo(f"River: {len(lines)} lines kept within {RIVER_MARGIN_M} m of the RW")
    return len(ranked)


def same_source(first, second):
    """True when two OGR layer sources name the same layer of the same file."""
    registry = QgsProviderRegistry.instance()
    parts = [registry.decodeUri("ogr", source) for source in (first, second)]
    paths = [os.path.normcase(os.path.abspath(part.get("path") or "")) for part in parts]
    return paths[0] == paths[1] and parts[0].get("layerName") == parts[1].get("layerName")


def add_basemap(project):
    """Put the OpenStreetMap world map at the bottom of the layer list, once per project.

    Raises ValueError if QGIS cannot create the tile layer.
    """
    if any(BASEMAP_HOST in layer.source() for layer in project.mapLayers().values()):
        return None
    layer = QgsRasterLayer(BASEMAP_SOURCE, BASEMAP_NAME, "wms")
    if not layer.isValid():
        raise ValueError("Could not add the OpenStreetMap basemap; add it from XYZ Tiles")
    project.addMapLayer(layer, False)
    project.layerTreeRoot().addLayer(layer)  # the last layer in the list draws underneath
    return layer


def zoom_to(layer):
    """Fit the QGIS map window to layer; does nothing outside the QGIS desktop."""
    from qgis.utils import iface

    if iface is None:
        return
    canvas = iface.mapCanvas()
    project = layer.project() or QgsProject.instance()
    transform = QgsCoordinateTransform(
        layer.crs(), canvas.mapSettings().destinationCrs(), project.transformContext()
    )
    extent = transform.transformBoundingBox(layer.extent())
    extent.scale(1.05)
    canvas.setExtent(extent)
    canvas.refresh()


def refreshed(style, basemap=False):
    """Wrap a style so a reloaded corridor layer replaces the copy an earlier row loaded.

    With basemap, the OpenStreetMap world map goes underneath and the map window follows
    the corridor as it grows.
    """

    def apply(layer):
        project = layer.project() or QgsProject.instance()
        older = [
            other.id()
            for other in project.mapLayers().values()
            if other.id() != layer.id()
            and other.providerType() == "ogr"
            and same_source(other.source(), layer.source())
        ]
        if older:
            project.removeMapLayers(older)
        layer.reload()  # an earlier row's layer still holds the old extent and count
        if not layer.customProperty(STYLED):
            style(layer)
            layer.setCustomProperty(STYLED, True)
        if basemap:
            add_basemap(project)
            zoom_to(layer)

    return apply


def load_corridor(context, path, basemap=False):
    """Load the corridor map, river on top, in place of the per-kelurahan layers.

    With basemap, the OpenStreetMap world map loads underneath.
    """
    note = (
        f"Styled by {SCORE_STYLE_NAME}. For the HIGH, MEDIUM and NO_RECORD colours, "
        f"right-click the layer and choose Styles → {CLASS_STYLE_NAME}."
    )
    layers = [(CORRIDOR_LAYER, "corridor_priority", 1, refreshed(apply_corridor_styles, basemap))]
    if open_layer(path, RIVER_LAYER) is not None:
        layers.append((RIVER_LAYER, RIVER_NAME, 2, refreshed(apply_river_style)))
    for index, (layer_name, title, sort_key, style) in enumerate(layers):
        details = QgsProcessingContext.LayerDetails(title, context.project(), "CORRIDOR_GPKG")
        details.forceName = True
        details.layerSortKey = sort_key  # greater keys draw on top: the river over the RW
        details.setPostProcessor(StylePostProcessor.create(style, "" if index else note))
        context.addLayerToLoadOnCompletion(layer_uri(path, layer_name), details)
