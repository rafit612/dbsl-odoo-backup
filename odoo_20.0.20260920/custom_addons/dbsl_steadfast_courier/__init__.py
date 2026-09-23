from . import models
from . import controllers

import logging

_logger = logging.getLogger(__name__)


def _post_install_hook(env):
    """Post-installation hook to initialize module data."""
    _logger.info('BD Parcel Connect: Running post-installation hook...')

    # Any post-installation setup can be added here
    # For example: setting up default configurations, creating records, etc.

    _logger.info('BD Parcel Connect: Post-installation completed successfully.')


def _uninstall_hook(env):
    """Uninstall hook to cleanup module data."""
    _logger.info('BD Parcel Connect: Running uninstall hook...')

    # Any cleanup operations can be added here

    _logger.info('BD Parcel Connect: Uninstall completed successfully.')