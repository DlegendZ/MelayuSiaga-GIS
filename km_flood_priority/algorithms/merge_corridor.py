"""Merge per-kelurahan rw_priority layers into one styled corridor ranking."""

from pathlib import Path

from qgis.core import (
    QgsCoordinateTransform,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsMapLayerStyle,
    QgsProcessing,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingOutputLayerDefinition,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterMultipleLayers,
    QgsRectangle,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QMetaType

from ..core.corridor import rank_corridor
from ..qgis_glue.io import value
from ..qgis_glue.styles import STYLE_DIR, load_qml, save_style_to_database
from .base import KMFloodAlgorithm, release_layers_on_refusal

REQUIRED = ("rw_no", "kelurahan", "priority_class", "n_episodes", "max_depth_cm", "final_score")
STYLE = STYLE_DIR / "corridor_priority.qml"
RIVER_STYLE = STYLE_DIR / "river.qml"
RIVER_NAME = "Kali Ciliwung"
RIVER_MARGIN_M = 1000  # keep the river this far beyond the RW extent


CLASS_STYLE_NAME, SCORE_STYLE_NAME = "priority class", "final_score"


def apply_corridor_styles(layer):
    """Show the final_score ranking map and keep the per-kelurahan class style one click away.

    Raises ValueError if a bundled QML file cannot be loaded.
    """
    load_qml(layer, STYLE_DIR / "rw_priority.qml")
    priority_class = QgsMapLayerStyle()
    priority_class.readFromLayer(layer)
    load_qml(layer, STYLE)
    styles = layer.styleManager()
    styles.renameStyle(styles.currentStyle(), SCORE_STYLE_NAME)
    styles.addStyle(CLASS_STYLE_NAME, priority_class)


def apply_river_style(layer):
    """Draw the river as a bold blue line labelled with its name."""
    load_qml(layer, RIVER_STYLE)


class StylePostProcessor(QgsProcessingLayerPostProcessorInterface):
    """Run a style function on an output layer when Processing loads it."""

    # C++ owns each processor, but SIP needs a Python reference to dispatch the callback.
    _instances = []

    @classmethod
    def create(cls, style, note=""):
        cls._instances[:] = [item for item in cls._instances if not sip.isdeleted(item)]
        processor = cls(style, note)
        cls._instances.append(processor)
        return processor

    def __init__(self, style, note):
        super().__init__()
        self.style, self.note = style, note

    def postProcessLayer(self, layer, context, feedback):
        try:
            self.style(layer)
        except ValueError as error:
            feedback.reportError(str(error))
            return
        layer.triggerRepaint()
        if self.note:
            feedback.pushInfo(self.note)


def embed_styles(destination, styles):
    """Store (name, qml, default) styles in a GeoPackage output so it opens styled anywhere.

    A batch run, a drag and drop or a reopened project then shows the same map. Other
    formats are left alone. Raises QgsProcessingException if a style cannot be stored.
    """
    if Path(destination.split("|")[0]).suffix.lower() != ".gpkg":
        return
    layer = QgsVectorLayer(destination, "styled output", "ogr")
    if not layer.isValid():
        raise QgsProcessingException(f"Could not reopen {destination} to store its style")
    try:
        for name, qml, default in styles:
            load_qml(layer, qml)
            save_style_to_database(layer, name, default)
    except ValueError as error:
        raise QgsProcessingException(str(error)) from error


def river_parameters(parameters, output):
    """Give an empty River output, as the batch grid leaves it, a file beside OUTPUT.

    Returns None when the user switched the river output off.
    """
    target = parameters.get("OUTPUT_RIVER")
    if target is None:
        return None
    definition = target if isinstance(target, QgsProcessingOutputLayerDefinition) else None
    text = definition.sink.staticValue() if definition else target
    if str(text or "").strip():
        return parameters
    base = Path(output.split("|")[0])
    path = (
        str(base.with_name(f"{base.stem}_river.gpkg"))
        if base.suffix.lower() == ".gpkg"
        else QgsProcessing.TEMPORARY_OUTPUT
    )
    project = definition.destinationProject if definition else None
    return {**parameters, "OUTPUT_RIVER": QgsProcessingOutputLayerDefinition(path, project)}


def river_fields():
    fields = QgsFields()
    fields.append(QgsField("name", QMetaType.Type.QString))
    return fields


def clip_river(river, fields, crs, extent, transform_context):
    """Yield the river lines inside extent, in crs, named after the source or the Ciliwung."""
    transform = QgsCoordinateTransform(river.sourceCrs(), crs, transform_context)
    has_name = "name" in river.fields().names()
    for feature in river.getFeatures():
        geometry = feature.geometry()
        geometry.transform(transform)
        geometry = geometry.clipped(extent)
        if geometry.isEmpty():
            continue
        geometry.convertToMultiType()
        output = QgsFeature(fields)
        output.setAttributes([(value(feature, "name") if has_name else None) or RIVER_NAME])
        output.setGeometry(geometry)
        yield output


def rw_priority_layer(path):
    """Open the rw_priority layer of a pipeline result, named after its file."""
    source = path if "|layername=" in path else f"{path}|layername=rw_priority"
    layer = QgsVectorLayer(source, Path(path.split("|")[0]).stem, "ogr")
    if not layer.isValid():
        raise QgsProcessingException(f"{path} has no rw_priority layer")
    return layer


class MergeCorridorAlgorithm(KMFloodAlgorithm):
    NAME = "merge_corridor"
    TITLE = "Merge kelurahan results into one corridor ranking"
    GROUP, GROUP_ID = "4. Corridor", "corridor"
    HELP = (
        "Combine the result GeoPackages of several pipeline runs, one per kelurahan, into one "
        "rw_priority layer ranked by final_score. Tip: run the pipeline as a batch first, one "
        "row per kelurahan, then select all its output files here. "
        "Ties go to more episodes, then deeper recorded water. "
        "corridor_rank 1 is the highest verification priority. The result loads in the "
        "final_score style, from pale yellow to dark red with HIGH RW outlined in red, MEDIUM "
        "RW in orange and the top 13 ranks labelled. A second style, priority class, matches "
        "each kelurahan's rw_priority layer; switch to it under the layer's Styles menu. "
        "Both styles are stored in the output GeoPackage. Every input must come from the same "
        "weights, because final_score is only comparable within one setting. "
        "Optionally give a river line layer, such as the Kali Ciliwung, to draw it on top "
        "as a bold blue line, clipped to 1 km around the RW. If River output is left empty, "
        "as in a batch row, the river is saved beside the ranking as <name>_river.gpkg."
    )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterMultipleLayers(
                "RESULTS",
                "Pipeline result GeoPackages, one per kelurahan",
                QgsProcessing.TypeFile,
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                "RIVER",
                "River line to highlight (Kali Ciliwung)",
                [QgsProcessing.TypeVectorLine],
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                "OUTPUT", "Corridor ranking", QgsProcessing.TypeVectorPolygon
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                "OUTPUT_RIVER",
                "River",
                QgsProcessing.TypeVectorLine,
                optional=True,
                createByDefault=True,
            )
        )

    @release_layers_on_refusal
    def processAlgorithm(self, parameters, context, feedback):
        layers = [
            rw_priority_layer(path)
            for path in self.parameterAsFileList(parameters, "RESULTS", context)
        ]
        if not layers:
            raise QgsProcessingException("Select at least one pipeline result GeoPackage")
        # Each GeoPackage numbers its own fid from 1, so copying it would collide in the output.
        names = [name for name in layers[0].fields().names() if name.lower() != "fid"]
        crs = layers[0].crs()
        rows, geometries = [], {}
        for layer in layers:
            missing = [name for name in REQUIRED if name not in layer.fields().names()]
            if missing:
                raise QgsProcessingException(
                    f"{layer.name()} is not a KM Flood Priority rw_priority layer "
                    f"(missing {', '.join(missing)})"
                )
            if [name for name in layer.fields().names() if name.lower() != "fid"] != names:
                raise QgsProcessingException(
                    f"{layer.name()} has different fields from {layers[0].name()}; "
                    "rerun both with the same plugin version"
                )
            transform = QgsCoordinateTransform(layer.crs(), crs, context.transformContext())
            for feature in layer.getFeatures():
                row = {name: value(feature, name) for name in names}
                geometry = feature.geometry()
                geometry.transform(transform)
                geometries[(row["kelurahan"], row["rw_no"])] = geometry
                rows.append(row)
            feedback.pushInfo(f"{layer.name()}: {layer.featureCount()} RW")
        try:
            ranked = rank_corridor(rows)
        except ValueError as error:
            raise QgsProcessingException(str(error)) from error

        fields = QgsFields()
        fields.append(QgsField("corridor_rank", QMetaType.Type.Int))
        for name in names:
            fields.append(layers[0].fields().field(name))
        sink, destination = self.parameterAsSink(
            parameters, "OUTPUT", context, fields, QgsWkbTypes.MultiPolygon, crs
        )
        if sink is None:
            raise QgsProcessingException("Could not create the corridor ranking")
        for row in ranked:
            if feedback.isCanceled():
                raise QgsProcessingException("Processing canceled")
            feature = QgsFeature(fields)
            feature.setAttributes([row["corridor_rank"], *(row[name] for name in names)])
            geometry = geometries[(row["kelurahan"], row["rw_no"])]
            geometry.convertToMultiType()
            feature.setGeometry(geometry)
            if not sink.addFeature(feature, QgsFeatureSink.Flag.FastInsert):
                raise QgsProcessingException("Could not write a corridor feature")
        sink.finalize()
        del sink  # release the GeoPackage before its styles are written into it
        embed_styles(
            destination,
            [
                (CLASS_STYLE_NAME, STYLE_DIR / "rw_priority.qml", False),
                (SCORE_STYLE_NAME, STYLE, True),
            ],
        )
        note = (
            f"Styled by {SCORE_STYLE_NAME}. For the HIGH, MEDIUM and NO_RECORD colours, "
            f"right-click the layer and choose Styles → {CLASS_STYLE_NAME}."
        )
        self.load_styled(context, destination, "corridor_priority", 1, apply_corridor_styles, note)
        feedback.pushInfo(
            f"Ranked {len(ranked)} RW from {len(layers)} layers; rank 1 is "
            f"{ranked[0]['kelurahan']} RW {ranked[0]['rw_no']} ({ranked[0]['final_score']})"
        )
        results = {"OUTPUT": destination}

        river = self.parameterAsSource(parameters, "RIVER", context)
        river_params = river_parameters(parameters, destination) if river is not None else None
        if river_params is not None:
            extent = QgsRectangle()
            for geometry in geometries.values():
                extent.combineExtentWith(geometry.boundingBox())
            extent.grow(RIVER_MARGIN_M)
            results["OUTPUT_RIVER"] = self.write_river(
                river_params, context, feedback, river, extent, crs
            )
            embed_styles(results["OUTPUT_RIVER"], [(RIVER_NAME, RIVER_STYLE, True)])
            self.load_styled(context, results["OUTPUT_RIVER"], RIVER_NAME, 2, apply_river_style)
        return results

    @staticmethod
    def load_styled(context, destination, name, sort_key, style, note=""):
        """Name, order and style an output that Processing will load into the project."""
        if not context.willLoadLayerOnCompletion(destination):
            return
        details = context.layerToLoadOnCompletionDetails(destination)
        details.name = name
        details.forceName = True
        details.layerSortKey = sort_key  # greater keys draw on top: the river over the RW
        details.setPostProcessor(StylePostProcessor.create(style, note))

    def write_river(self, parameters, context, feedback, river, extent, crs):
        """Copy the river lines inside extent into OUTPUT_RIVER with a name field."""
        fields = river_fields()
        sink, destination = self.parameterAsSink(
            parameters, "OUTPUT_RIVER", context, fields, QgsWkbTypes.MultiLineString, crs
        )
        if sink is None:
            raise QgsProcessingException("Could not create the river output")
        written = 0
        for output in clip_river(river, fields, crs, extent, context.transformContext()):
            if not sink.addFeature(output, QgsFeatureSink.Flag.FastInsert):
                raise QgsProcessingException("Could not write a river feature")
            written += 1
        sink.finalize()
        del sink
        if not written:
            feedback.reportError("The river layer has no line within 1 km of the RW")
        feedback.pushInfo(f"River: {written} lines kept within {RIVER_MARGIN_M} m of the RW")
        return destination
