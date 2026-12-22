"""Worker processes that start the same way everywhere: spawn, top-level functions, picklable
arguments, and a stop that is asked for and waited on."""
import multiprocessing


def square(number):
    return number * number


def map_squares(numbers, processes=2):
    """Under spawn the child imports this module afresh, so `square` is importable and nothing
    here runs at import time."""
    with multiprocessing.get_context("spawn").Pool(processes) as pool:
        return pool.map(square, list(numbers))


def serve(stop, ready, results):
    """Work until asked to stop. `ready` tells the parent the loop is running, so no test sleeps."""
    handled = 0
    ready.set()
    while not stop.wait(0.01):
        handled += 1
    results.put(handled)


def start_server():
    context = multiprocessing.get_context("spawn")
    stop, ready, results = context.Event(), context.Event(), context.Queue()
    process = context.Process(target=serve, args=(stop, ready, results))
    process.start()
    return process, stop, ready, results


def stop_server(process, stop, results, timeout=10.0):
    """Cooperative shutdown: ask, wait, and only then end a process that did not answer. Returns
    (exit code, loops handled or None)."""
    stop.set()
    handled = None
    try:
        handled = results.get(timeout=timeout)
    except Exception:
        pass
    process.join(timeout)
    if process.is_alive():
        process.terminate()
        process.join(timeout)
    return process.exitcode, handled
