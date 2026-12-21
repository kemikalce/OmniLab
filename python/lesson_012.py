print("OMNILAB - POPULATION VARIATION")

population_a = [40, 40, 40, 40, 40]
population_b = [10, 20, 40, 60, 70]

average_a = sum(population_a) / len(population_a)
average_b = sum(population_b) / len(population_b)

print("Population A average:", average_a)
print("Population B average:", average_b)

print("Population A minimum:", min(population_a))
print("Population A maximum:", max(population_a))

print("Population B minimum:", min(population_b))
print("Population B maximum:", max(population_b))

print("Population A range:", max(population_a) - min(population_a))
print("Population B range:", max(population_b) - min(population_b))
