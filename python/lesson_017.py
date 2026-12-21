print("OMNILAB - ORGANISM ENERGY MODEL")

organism = {
    "energy": 80,
    "health": 100,
    "age": 0
}

energy_cost = 15

organism["energy"] -= energy_cost
organism["age"] += 1

if organism["energy"] <= 0:
    organism["health"] = 0

print("Energy remaining:", organism["energy"])
print("Health:", organism["health"])
print("Age:", organism["age"])
