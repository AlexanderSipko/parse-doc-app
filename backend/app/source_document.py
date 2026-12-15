"""Small metadata needed to reopen the same scan without keeping its bytes."""
from typing import Literal

from pydantic import BaseModel


class SheetLayout(BaseModel):
    rotation: Literal[0, 90, 180, 270] = 0
    split: Literal["none", "vertical", "horizontal"] = "none"
