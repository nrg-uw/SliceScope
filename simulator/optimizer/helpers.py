"""
This module contains helper functions and decorators e.g., to measure the execution time of a function.
"""

import time

def measure_time(func):
    """Decorator to measure the execution time of a function."""
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        execution_time = (end_time - start_time) * 1000  # Convert to milliseconds
        print(f"Function '{func.__name__}' executed in {execution_time:.2f} ms")
        return result
    return wrapper


def print_function_calls(func):
    """Decorator to print the function name, arguments, and return value."""
    def wrapper(*args, **kwargs):
        print(f"Calling {func.__name__} with args: {args}, kwargs: {kwargs}")
        result = func(*args, **kwargs)
        print(f"{func.__name__} returned: {result}")
        return result

    return wrapper