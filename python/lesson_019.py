import numpy as np

print("OMNILAB - POPULATION LIFE CYCLE")

population = np.array([100, 80, 60, 40, 20])

energy_cost = 15

for day in range(1, 8):

    population = population - energy_cost

    population[population < 0] = 0

    survivors = np.sum(population > 0)

    print(
        "Day:", day,
        "| Population:", population,
        "| Survivors:", survivors
    )

    if survivors == 0:
        print("Population extinction.")
        break

print("Final population:", np.sum(population > 0))
