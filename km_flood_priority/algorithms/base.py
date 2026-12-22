"""Shared English Processing metadata and parameter definitions."""

from functools import wraps
from pathlib import Path

from qgis.core import (
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterString,
)
from qgis.PyQt.QtGui import QIcon

CLAIM_LIMITS = (
    "Results describe verification priority based on recorded events. "
    "No recorded event (≠ safe). Access without verified supporting evidence is UNKNOWN. "
    "The pedestrian graph is undirected and uses existing vertices, not a flood simulation."
)


def release_layers_on_refusal(process):
    """Raise a refusal again without its traceback, so the layers it opened close at once.

    QGIS 3.44 keeps the traceback of an algorithm's exception until Python shuts down. Any
    layer held by those frames is then deleted after QGIS itself, which crashes QGIS on exit.
    """

    @wraps(process)
    def wrapper(self, parameters, context, feedback):
        try:
            return process(self, parameters, context, feedback)
        except QgsProcessingException as error:
            message = str(error)
        raise QgsProcessingException(message)

    return wrapper


class KMFloodAlgorithm(QgsProcessingAlgorithm):
    NAME = ""
    TITLE = ""
    GROUP = "2. Analysis"
    GROUP_ID = "analysis"
    HELP = ""

    def name(self):
        return self.NAME

    def displayName(self):
        return self.TITLE

    def group(self):
        return self.GROUP

    def groupId(self):
        return self.GROUP_ID

    def createInstance(self):
        return self.__class__()

    def shortHelpString(self):
        return f"{self.HELP}\n\n{CLAIM_LIMITS}"

    def icon(self):
        return QIcon(str(Path(__file__).parents[1] / "icon.svg"))

    def add_rw(self):
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                "RW_LAYER", "RW analysis units", [QgsProcessing.TypeVectorPolygon]
            )
        )
        self.addParameter(
            QgsProcessingParameterField("RW_FIELD", "RW number field", "wadmrw", "RW_LAYER")
        )

    def add_area(self):
        self.addParameter(QgsProcessingParameterString("KELURAHAN", "Kelurahan", "KAMPUNG MELAYU"))
        self.addParameter(QgsProcessingParameterString("KECAMATAN", "Kecamatan", "JATINEGARA"))
