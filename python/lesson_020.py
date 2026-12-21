import numpy as np

print("OMNILAB - ENVIRONMENTAL PRESSURE EXPERIMENT")

initial_population = np.array([100, 80, 60, 40, 20])

environment_A = initial_population.copy()
environment_B = initial_population.copy()

cost_A = 15
cost_B = 5

for day in range(1, 8):

    environment_A = np.maximum(environment_A - cost_A, 0)
    environment_B = np.maximum(environment_B - cost_B, 0)

    survivors_A = np.sum(environment_A > 0)
    survivors_B = np.sum(environment_B > 0)

    print("Day:", day)
    print("Environment A survivors:", survivors_A)
    print("Environment B survivors:", survivors_B)

print("\nFINAL RESULTS")
print("Environment A:", survivors_A)
print("Environment B:", survivors_B)
