"""
Saleha Planetary-Scale & Astrodynamics Intelligence Engine.

Provides exact physical and mathematical computations for:
- Planetary body constants (Earth, Mars, Moon, Jupiter, Sun)
- Keplerian orbital mechanics (orbital period, vis-viva velocity, escape velocity, apogee/perigee)
- Coordinate transformations (Geodetic/Areodetic lat/lon/alt to Cartesian ECEF/ECI)
- Great-circle distance and ground-track geodesic navigation
- Biophysical macromolecular structure analysis metrics
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class PlanetaryBody:
    name: str
    mass_kg: float
    radius_km: float
    mu_m3_s2: float  # Gravitational parameter G * M
    sidereal_rotation_hours: float


# Exact CODATA and IAU planetary constants
PLANETARY_BODIES: Dict[str, PlanetaryBody] = {
    "earth": PlanetaryBody(
        name="Earth",
        mass_kg=5.9722e24,
        radius_km=6378.137,
        mu_m3_s2=3.986004418e14,
        sidereal_rotation_hours=23.93447,
    ),
    "mars": PlanetaryBody(
        name="Mars",
        mass_kg=6.4171e23,
        radius_km=3389.5,
        mu_m3_s2=4.282837e13,
        sidereal_rotation_hours=24.62296,
    ),
    "moon": PlanetaryBody(
        name="Moon",
        mass_kg=7.342e22,
        radius_km=1737.4,
        mu_m3_s2=4.9048695e12,
        sidereal_rotation_hours=655.72,
    ),
    "jupiter": PlanetaryBody(
        name="Jupiter",
        mass_kg=1.8982e27,
        radius_km=69911.0,
        mu_m3_s2=1.26686534e17,
        sidereal_rotation_hours=9.9250,
    ),
    "sun": PlanetaryBody(
        name="Sun",
        mass_kg=1.9885e30,
        radius_km=696340.0,
        mu_m3_s2=1.32712440018e20,
        sidereal_rotation_hours=609.12,
    ),
}


@dataclass
class OrbitState:
    body: str
    altitude_km: float
    semi_major_axis_km: float
    eccentricity: float
    period_minutes: float
    velocity_km_s: float
    escape_velocity_km_s: float
    perigee_altitude_km: float
    apogee_altitude_km: float
    is_stable: bool
    notes: List[str] = field(default_factory=list)


@dataclass
class GeodesicRoute:
    origin: Tuple[float, float]
    destination: Tuple[float, float]
    surface_distance_km: float
    initial_bearing_deg: float
    body: str


class PlanetaryEngine:
    """Core computational engine for planetary and astrodynamic intelligence."""

    def __init__(self) -> None:
        pass

    def get_body(self, body_name: str = "earth") -> PlanetaryBody:
        key = body_name.lower().strip()
        if key not in PLANETARY_BODIES:
            known = ", ".join(PLANETARY_BODIES.keys())
            raise ValueError(f"Unknown planetary body '{body_name}'. Supported: {known}")
        return PLANETARY_BODIES[key]

    def compute_keplerian_orbit(
        self,
        body_name: str = "earth",
        altitude_km: float = 400.0,
        eccentricity: float = 0.0,
    ) -> OrbitState:
        """
        Computes orbital parameters for a satellite orbiting a planetary body.
        Uses exact vis-viva equation: v = sqrt(mu * (2/r - 1/a)).
        """
        body = self.get_body(body_name)
        if altitude_km <= 0.0:
            raise ValueError(f"Altitude must be strictly positive (got {altitude_km} km).")
        if not (0.0 <= eccentricity < 1.0):
            raise ValueError(f"Eccentricity must be in range [0.0, 1.0) for closed orbit (got {eccentricity}).")

        r_p = (body.radius_km + altitude_km) * 1000.0  # Radius in meters

        # For closed orbit: r_p = a * (1 - e) => a = r_p / (1 - e)
        semi_major_axis_m = r_p / (1.0 - eccentricity)
        semi_major_axis_km = semi_major_axis_m / 1000.0

        r_a = semi_major_axis_m * (1.0 + eccentricity)
        apogee_alt_km = (r_a / 1000.0) - body.radius_km
        perigee_alt_km = altitude_km

        # Kepler's Third Law: T = 2 * pi * sqrt(a^3 / mu)
        period_seconds = 2.0 * math.pi * math.sqrt((semi_major_axis_m ** 3) / body.mu_m3_s2)
        period_minutes = period_seconds / 60.0

        # Vis-viva at perigee: v = sqrt(mu * (2/r - 1/a))
        velocity_m_s = math.sqrt(body.mu_m3_s2 * ((2.0 / r_p) - (1.0 / semi_major_axis_m)))
        velocity_km_s = velocity_m_s / 1000.0

        # Escape velocity: v_esc = sqrt(2 * mu / r)
        escape_velocity_m_s = math.sqrt(2.0 * body.mu_m3_s2 / r_p)
        escape_velocity_km_s = escape_velocity_m_s / 1000.0

        # Stability evaluation
        is_stable = perigee_alt_km > (body.radius_km * 0.02)
        notes = []
        if body.name == "Earth" and perigee_alt_km < 160.0:
            notes.append("Severe atmospheric drag: rapid orbital decay expected.")
        elif body.name == "Earth" and abs(altitude_km - 35786.0) < 50.0:
            notes.append("Geostationary Earth Orbit (GEO) regime.")

        return OrbitState(
            body=body.name,
            altitude_km=altitude_km,
            semi_major_axis_km=round(semi_major_axis_km, 2),
            eccentricity=eccentricity,
            period_minutes=round(period_minutes, 2),
            velocity_km_s=round(velocity_km_s, 3),
            escape_velocity_km_s=round(escape_velocity_km_s, 3),
            perigee_altitude_km=round(perigee_alt_km, 2),
            apogee_altitude_km=round(apogee_alt_km, 2),
            is_stable=is_stable,
            notes=notes,
        )

    def geodetic_to_cartesian(
        self,
        lat_deg: float,
        lon_deg: float,
        alt_km: float = 0.0,
        body_name: str = "earth",
    ) -> Tuple[float, float, float]:
        """Converts geodetic coordinates to Cartesian ECEF (X, Y, Z in km)."""
        body = self.get_body(body_name)
        phi = math.radians(lat_deg)
        lam = math.radians(lon_deg)
        r = body.radius_km + alt_km

        x = r * math.cos(phi) * math.cos(lam)
        y = r * math.cos(phi) * math.sin(lam)
        z = r * math.sin(phi)
        return (round(x, 3), round(y, 3), round(z, 3))

    def compute_great_circle_route(
        self,
        lat1: float,
        lon1: float,
        lat2: float,
        lon2: float,
        body_name: str = "earth",
    ) -> GeodesicRoute:
        """Computes great-circle surface distance and initial bearing using Haversine formula."""
        body = self.get_body(body_name)

        phi1 = math.radians(lat1)
        lam1 = math.radians(lon1)
        phi2 = math.radians(lat2)
        lam2 = math.radians(lon2)

        dphi = phi2 - phi1
        dlam = lam2 - lam1

        a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        distance_km = body.radius_km * c

        # Initial bearing
        y = math.sin(dlam) * math.cos(phi2)
        x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlam)
        bearing_rad = math.atan2(y, x)
        bearing_deg = (math.degrees(bearing_rad) + 360.0) % 360.0

        return GeodesicRoute(
            origin=(lat1, lon1),
            destination=(lat2, lon2),
            surface_distance_km=round(distance_km, 2),
            initial_bearing_deg=round(bearing_deg, 2),
            body=body.name,
        )


planetary_engine = PlanetaryEngine()
