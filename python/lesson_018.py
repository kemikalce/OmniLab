print("OMNILAB - ORGANISM LIFE CYCLE")

organism = {
    "energy": 100,
    "health": 100,
    "age": 0
}

energy_cost = 15

for day in range(1, 8):

    organism["energy"] -= energy_cost
    organism["age"] += 1

    if organism["energy"] <= 0:
        organism["health"] = 0

    print(
        "Day:", day,
        "| Energy:", organism["energy"],
        "| Health:", organism["health"]
    )

    if organism["health"] <= 0:
        print("Organism has died.")
        break

print("Final age:", organism["age"])
