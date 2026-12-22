"""Run the pipeline for every kelurahan in a corridor folder, then merge into one ranking."""

from pathlib import Path

from qgis.core import (
    QgsProcessing,
    QgsProcessingContext,
    QgsProcessingException,
    QgsProcessingMultiStepFeedback,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
    QgsVectorLayer,
)

from .base import KMFloodAlgorithm, release_layers_on_refusal
from .run_pipeline import RunPipelineAlgorithm

# Files run_corridor.py prepares inside each kelurahan folder, keyed by pipeline parameter.
KELURAHAN_FILES = {
    "INPUTS": "processed/inputs.gpkg",
    "EVENTS_CSV": "processed/events_all.csv",
    "SOURCES_CSV": "clean/sources.csv",
    "FACTORS_CSV": "processed/factors.csv",
}
# Pipeline settings offered under Advanced; every kelurahan uses the same values.
SHARED_SETTINGS = (
    "FLOOD_PRONE_WEIGHT",
    "TERRAIN_WEIGHT",
    "EMBANKMENT_REDUCTION",
    "EPISODE_GAP_DAYS",
    "REC_HIGH",
    "REC_MED",
    "DEPTH_HIGH_CM",
)


def kelurahan_folders(root):
    """Return the subfolders of root that hold prepared pipeline inputs, sorted by name.

    Folders without processed/inputs.gpkg (such as ppid) are skipped. Raises
    QgsProcessingException if a kelurahan folder lacks another file or none is found.
    """
    root = Path(root)
    folders = sorted(path.parent.parent for path in root.glob("*/processed/inputs.gpkg"))
    for folder in folders:
        missing = [name for name in KELURAHAN_FILES.values() if not (folder / name).is_file()]
        if missing:
            raise QgsProcessingException(
                f"{folder.name} is missing {', '.join(missing)}; run run_corridor.py for it first"
            )
    if not folders:
        raise QgsProcessingException(
            f"{root} has no kelurahan folder with processed/inputs.gpkg. "
            "Choose the corridor data folder, for example data\\corridor."
        )
    return folders


def kelurahan_names(inputs):
    """Read the kelurahan and kecamatan names from the boundary layer of inputs.gpkg."""
    layer = QgsVectorLayer(f"{inputs}|layername=kelurahan_boundary", "boundary", "ogr")
    feature = next(layer.getFeatures(), None) if layer.isValid() else None
    names = layer.fields().names() if layer.isValid() else []
    if feature is None or not {"wadmkd", "wadmkc"} <= set(names):
        raise QgsProcessingException(f"{inputs} has no kelurahan_boundary with wadmkd and wadmkc")
    return str(feature["wadmkd"]).strip(), str(feature["wadmkc"]).strip()


class RunCorridorAlgorithm(KMFloodAlgorithm):
    NAME = "run_corridor"
    TITLE = "Run whole corridor (every kelurahan, then merge)"
    GROUP, GROUP_ID = "4. Corridor", "corridor"
    HELP = (
        "One click from prepared data to the final corridor map. Choose the corridor data "
        "folder, which has one subfolder per kelurahan as prepared by run_corridor.py. The "
        "algorithm runs the full pipeline for each kelurahan, reading its name and kecamatan "
        "from the kelurahan boundary, and saves one result GeoPackage per kelurahan in the "
        "results folder. It then merges them into one ranking, exactly as Merge kelurahan "
        "results into one corridor ranking does. Only the final map loads: the ranking in the "
        "final_score style and, if a river is given, the river on top. Weights and class "
        "thresholds are under Advanced and apply to every kelurahan."
    )

    def initAlgorithm(self, config=None):
        folder = QgsProcessingParameterFile(
            "CORRIDOR_FOLDER",
            "Corridor data folder (one subfolder per kelurahan)",
            behavior=QgsProcessingParameterFile.Folder,
        )
        self.addParameter(folder)
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                "RIVER",
                "River line to highlight (Kali Ciliwung)",
                [QgsProcessing.TypeVectorLine],
                optional=True,
            )
        )
        pipeline = RunPipelineAlgorithm()
        pipeline.initAlgorithm()
        for name in SHARED_SETTINGS:
            clone = pipeline.parameterDefinition(name).clone()
            clone.setFlags(clone.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
            self.addParameter(clone)
        self.addParameter(
            QgsProcessingParameterFolderDestination(
                "RESULTS_FOLDER", "Folder for the per-kelurahan result GeoPackages"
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
        import processing

        folders = kelurahan_folders(self.parameterAsFile(parameters, "CORRIDOR_FOLDER", context))
        results_folder = Path(self.parameterAsFileOutput(parameters, "RESULTS_FOLDER", context))
        results_folder.mkdir(parents=True, exist_ok=True)
        steps = QgsProcessingMultiStepFeedback(len(folders) + 1, feedback)
        shared = {name: parameters[name] for name in SHARED_SETTINGS if name in parameters}
        results = []
        for step, folder in enumerate(folders):
            if feedback.isCanceled():
                raise QgsProcessingException("Processing canceled")
            steps.setCurrentStep(step)
            inputs = folder / KELURAHAN_FILES["INPUTS"]
            kelurahan, kecamatan = kelurahan_names(inputs)
            output = results_folder / f"{folder.name}.gpkg"
            steps.pushInfo(f"[{step + 1}/{len(folders)}] {kelurahan}, {kecamatan}")
            # A project-less context stops each pipeline run from loading its 11 layers;
            # only the merged map below should reach the project.
            child_context = QgsProcessingContext()
            child_context.setTransformContext(context.transformContext())
            child_context.setInvalidGeometryCheck(context.invalidGeometryCheck())
            processing.run(
                "kmflood:run_pipeline",
                {
                    **shared,
                    "RW_LAYER": f"{inputs}|layername=rw",
                    "RW_FIELD": "wadmrw",
                    "ROADS": f"{inputs}|layername=roads",
                    "SAFE_POINTS": f"{inputs}|layername=safe_points",
                    "KELURAHAN_BOUNDARY": f"{inputs}|layername=kelurahan_boundary",
                    "EVENTS_CSV": str(folder / KELURAHAN_FILES["EVENTS_CSV"]),
                    "SOURCES_CSV": str(folder / KELURAHAN_FILES["SOURCES_CSV"]),
                    "FACTORS_CSV": str(folder / KELURAHAN_FILES["FACTORS_CSV"]),
                    "KELURAHAN": kelurahan,
                    "KECAMATAN": kecamatan,
                    "OVERWRITE": True,
                    "OUTPUT_GPKG": str(output),
                },
                context=child_context,
                feedback=steps,
                is_child_algorithm=True,
            )
            results.append(str(output))

        steps.setCurrentStep(len(folders))
        merged = processing.run(
            "kmflood:merge_corridor",
            {
                "RESULTS": results,
                "RIVER": parameters.get("RIVER"),
                "OUTPUT": parameters["OUTPUT"],
                "OUTPUT_RIVER": parameters.get("OUTPUT_RIVER"),
            },
            context=context,
            feedback=steps,
            is_child_algorithm=True,
        )
        outputs = {"RESULTS_FOLDER": str(results_folder), "OUTPUT": merged["OUTPUT"]}
        if merged.get("OUTPUT_RIVER"):
            outputs["OUTPUT_RIVER"] = merged["OUTPUT_RIVER"]
        return outputs
