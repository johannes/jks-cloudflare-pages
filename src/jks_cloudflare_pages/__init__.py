"""Deploy a static site to Cloudflare Pages by direct upload, without Node.js or Wrangler.

Not an official Cloudflare client. The upload calls are not documented by Cloudflare; see README.
"""
from .deployer import DeployResult, PagesDeployer
from .errors import (ApiError, AuthenticationError, ConfigurationError, LimitError, PagesError,
                     ProjectNotFoundError, TransportError)
from .files import DEFAULT_IGNORE, PagesFile, files_from_directory
from .hashing import page_hash

__version__ = "0.1.0"

__all__ = ["ApiError", "AuthenticationError", "ConfigurationError", "DEFAULT_IGNORE", "DeployResult",
           "LimitError", "PagesDeployer", "PagesError", "PagesFile", "ProjectNotFoundError",
           "TransportError", "files_from_directory", "page_hash", "__version__"]
