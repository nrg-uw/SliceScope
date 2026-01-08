import tqdm


def sim_ticker(env, duration, interval=1.0):
    """
    Shows a progress bar for a simulation.
    Args:
        env (simpy.Environment): the simulation environment
        duration (float): duration of the simulation
        interval (float): interval of the simulation
    """
    # Calculate the number of full steps and any remaining time
    num_steps = int(duration // interval)
    remaining_time = duration - num_steps * interval

    # Show the progress bar for the full steps
    for _ in tqdm.tqdm(range(num_steps), desc="Simulation Progress", ncols=100):
        yield env.timeout(interval)

    # Handle any remaining time after the last interval
    if remaining_time > 0:
        yield env.timeout(remaining_time)
        # Update the progress bar for the remaining time
        tqdm.tqdm.write("Simulation Progress: 100%")
