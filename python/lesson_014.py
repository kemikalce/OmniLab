import numpy as np

print("OMNILAB - RANDOM POPULATION GENERATOR")

population = np.random.randint(10, 101, size=10)

print("Generated population:", population)

print("Average energy:", np.mean(population))
print("Minimum energy:", np.min(population))
print("Maximum energy:", np.max(population))
print("Standard deviation:", np.std(population))
