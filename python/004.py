print("OMNILAB - POPULATION SIMULATION")

population = int(input("Enter initial population: "))

growth_rate = 0.20

final_population = population + int(population * growth_rate)

print("Initial population:", population)
print("Growth rate:", growth_rate)
print("Final population:", final_population)
