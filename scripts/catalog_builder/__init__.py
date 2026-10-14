"""Build the canonical provider catalogs from official provider documentation."""

from . import aws, azure, gcp

PROVIDERS = {"azure": azure.build, "aws": aws.build, "gcp": gcp.build}
