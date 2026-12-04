"""User-facing metadata model.

Case metadata is shared by every slide of one patient. Slide metadata is
entered once per file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

STAIN_KEYS = ("H&E", "PAS", "Giemsa", "Trichrome", "Other")

STAIN_LABELS = {
    "H&E": "H&E",
    "PAS": "PAS",
    "Giemsa": "Giemsa",
    "Trichrome": "Trichrome",
    "Other": "Other (describe)",
}

SEX_CODES = ("", "M", "F", "O")


@dataclass
class CaseMetadata:
    patient_id: str = ""
    family_name: str = ""
    given_name: str = ""
    middle_name: str = ""
    name_prefix: str = ""
    name_suffix: str = ""
    birth_date: str = ""  # YYYYMMDD
    sex: str = ""
    accession_number: str = ""
    study_id: str = ""
    study_description: str = ""
    referring_physician_name: str = ""
    manufacturer: str = ""
    manufacturer_model: str = ""
    include_confidential: bool = True

    @property
    def patient_name(self) -> str:
        components = [
            self.family_name.strip(),
            self.given_name.strip(),
            self.middle_name.strip(),
            self.name_prefix.strip(),
            self.name_suffix.strip(),
        ]
        while components and not components[-1]:
            components.pop()
        return "^".join(components)

    @property
    def effective_study_id(self) -> str:
        return self.study_id.strip() or self.accession_number.strip()


@dataclass
class SlideMetadata:
    path: str
    container_identifier: str = ""
    specimen_identifier: str = ""
    stain: str = "H&E"
    custom_stain: str = ""
    series_description: str = ""

    @property
    def name(self) -> str:
        return Path(self.path).name

    @property
    def effective_specimen_identifier(self) -> str:
        return self.specimen_identifier.strip() or self.container_identifier.strip()

    @property
    def stain_label(self) -> str:
        if self.stain == "Other":
            return self.custom_stain.strip() or "Other"
        return STAIN_LABELS.get(self.stain, self.stain)
