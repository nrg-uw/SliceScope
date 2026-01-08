import logging

def setup_logger(logger_name, log_level=logging.INFO):
    # Get the logger
    logger = logging.getLogger(logger_name)
    logger.setLevel(log_level)

    # Check if handlers are already set up to prevent adding duplicates
    if not logger.hasHandlers():
        # Create a console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(log_level)

        # Create a formatter and set it for the console handler
        formatter = logging.Formatter(
            "%(asctime)s | %(name)s | %(levelname)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        console_handler.setFormatter(formatter)

        # Add the console handler to the logger
        logger.addHandler(console_handler)

    return logger