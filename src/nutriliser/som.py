"""Soil organic matter projection with the Hénin–Dupuis one-compartment model.

C(t+1) = C(t) * (1 - k) + sum(h_i * input_i)
C in t C/ha (topsoil), k = annual mineralisation rate, h_i = humification coefficient of input i.
SOM % is derived from C with the van Bemmelen factor and the topsoil mass in the model pack.
"""
from __future__ import annotations


def project_som(som_pct_now: float, years: int, inputs_t_dm_ha: dict[str, float], params: dict) -> list[float]:
    mass = params["topsoil_mass_t_ha"]
    factor = params["som_to_c_factor"]           # SOM = C * factor
    k = params["k_mineralisation"]
    h = params["humification"]
    c = som_pct_now / 100 * mass / factor
    out = [round(som_pct_now, 3)]
    for _ in range(years):
        humus_c = sum(h[name] * qty * params["c_content_of_dm"] for name, qty in inputs_t_dm_ha.items())
        c = c * (1 - k) + humus_c
        out.append(round(c * factor / mass * 100, 3))
    return out
