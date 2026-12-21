import numpy as np

print("OMNILAB - NUMERICAL RESEARCH")

population = np.array([20, 35, 50, 15, 80])

print("Original population:", population)

print("Doubled energy:", population * 2)

print("Squared energy:", population ** 2)

print("Average:", np.mean(population))

print("Standard deviation:", np.std(population))

print("Minimum:", np.min(population))

print("Maximum:", np.max(population))
