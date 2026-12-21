print("OMNILAB - FUNCTION EXPERIMENT")


def calculate_energy(energy, gain):

    new_energy = energy + gain

    return new_energy


organism_1 = calculate_energy(10, 5)
organism_2 = calculate_energy(20, 10)
organism_3 = calculate_energy(30, 15)


print("Organism 1:", organism_1)
print("Organism 2:", organism_2)
print("Organism 3:", organism_3)
