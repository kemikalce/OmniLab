print("OMNILAB - ORGANISM HEALTH CLASSIFIER")

energy = int(input("Enter organism energy: "))

if energy < 20:
    print("CRITICAL: Organism is near death.")

elif energy < 50:
    print("WEAK: Organism needs more energy.")

else:
    print("HEALTHY: Organism is stable.")
