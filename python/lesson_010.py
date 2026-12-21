print("OMNILAB - POPULATION ANALYSIS")

population = [20, 35, 50, 15, 80]

for energy in population:

    if energy < 20:
        print(energy, "- CRITICAL")

    elif energy < 50:
        print(energy, "- WEAK")

    else:
        print(energy, "- HEALTHY")
