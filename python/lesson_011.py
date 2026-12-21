print("OMNILAB - POPULATION STATISTICS")

population = [20, 35, 50, 15, 80]

survivors = 0
critical = 0

for energy in population:

    if energy >= 20:
        survivors += 1
    else:
        critical += 1

total = len(population)

survival_rate = (survivors / total) * 100
mortality_rate = (critical / total) * 100

average_energy = sum(population) / total

print("Total organisms:", total)
print("Survivors:", survivors)
print("Critical organisms:", critical)
print("Survival rate:", survival_rate, "%")
print("Mortality rate:", mortality_rate, "%")
print("Average energy:", average_energy)
