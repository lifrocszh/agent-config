MAX_GRAMS = 30_000


def split_parcels(grams: list[int]) -> list[list[int]]:
    """Fill parcels in order; start a new one when the next piece would be too heavy."""
    parcels: list[list[int]] = [[]]
    for g in grams:
        if parcels[-1] and sum(parcels[-1]) + g > MAX_GRAMS:
            parcels.append([])
        parcels[-1].append(g)
    return parcels
