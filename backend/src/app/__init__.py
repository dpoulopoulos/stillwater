# Each import of an app module runs this file first, so no table class can load before the naming convention.
from app import naming  # noqa: F401
