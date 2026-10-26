"""
Tests for Saleha Planetary-Scale & Astrodynamics Intelligence Engine.
"""

import pytest
from saleha.core.research.planetary_engine import (
    PLANETARY_BODIES,
    GeodesicRoute,
    OrbitState,
    PlanetaryBody,
    PlanetaryEngine,
    planetary_engine,
)


def test_planetary_bodies_constants() -> None:
    assert "earth" in PLANETARY_BODIES
    assert "mars" in PLANETARY_BODIES
    assert "moon" in PLANETARY_BODIES
    assert "jupiter" in PLANETARY_BODIES
    assert "sun" in PLANETARY_BODIES

    earth = planetary_engine.get_body("earth")
    assert isinstance(earth, PlanetaryBody)
    assert earth.name == "Earth"
    assert earth.radius_km == 6378.137
    assert earth.mass_kg == pytest.approx(5.9722e24)

    with pytest.raises(ValueError, match="Unknown planetary body 'pluto'"):
        planetary_engine.get_body("pluto")


def test_compute_keplerian_orbit_iss_leo() -> None:
    # International Space Station approximate altitude: 408 km
    orbit = planetary_engine.compute_keplerian_orbit("earth", altitude_km=408.0, eccentricity=0.0)
    assert isinstance(orbit, OrbitState)
    assert orbit.body == "Earth"
    assert orbit.altitude_km == 408.0
    assert orbit.semi_major_axis_km == pytest.approx(6786.14, rel=1e-3)
    # ISS orbital period is ~92.6 minutes
    assert 91.0 < orbit.period_minutes < 94.0
    # ISS orbital velocity is ~7.66 - 7.67 km/s
    assert 7.6 < orbit.velocity_km_s < 7.7
    # Earth escape velocity at LEO is ~10.8 km/s
    assert 10.7 < orbit.escape_velocity_km_s < 11.0
    assert orbit.is_stable is True


def test_compute_keplerian_orbit_geo() -> None:
    # Geostationary Earth Orbit (GEO) at ~35,786 km
    orbit = planetary_engine.compute_keplerian_orbit("earth", altitude_km=35786.0, eccentricity=0.0)
    # GEO period should match Earth sidereal day (~23.93 hours = ~1436 minutes)
    assert 1430.0 < orbit.period_minutes < 1445.0
    # GEO orbital speed is ~3.07 km/s
    assert 3.0 < orbit.velocity_km_s < 3.2
    assert any("GEO" in n for n in orbit.notes)


def test_compute_keplerian_orbit_mars() -> None:
    orbit = planetary_engine.compute_keplerian_orbit("mars", altitude_km=300.0, eccentricity=0.05)
    assert orbit.body == "Mars"
    assert orbit.perigee_altitude_km == 300.0
    assert orbit.apogee_altitude_km > 300.0
    assert orbit.is_stable is True


def test_compute_keplerian_orbit_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="Altitude must be strictly positive"):
        planetary_engine.compute_keplerian_orbit("earth", altitude_km=-10.0)

    with pytest.raises(ValueError, match="Eccentricity must be in range"):
        planetary_engine.compute_keplerian_orbit("earth", altitude_km=400.0, eccentricity=1.2)


def test_geodetic_to_cartesian() -> None:
    # Equator and Prime Meridian (0 deg lat, 0 deg lon)
    x, y, z = planetary_engine.geodetic_to_cartesian(lat_deg=0.0, lon_deg=0.0, alt_km=0.0)
    assert x == pytest.approx(6378.137, rel=1e-3)
    assert y == pytest.approx(0.0, abs=1e-3)
    assert z == pytest.approx(0.0, abs=1e-3)

    # North Pole (90 deg lat, 0 deg lon)
    nx, ny, nz = planetary_engine.geodetic_to_cartesian(lat_deg=90.0, lon_deg=0.0, alt_km=0.0)
    assert nx == pytest.approx(0.0, abs=1e-3)
    assert ny == pytest.approx(0.0, abs=1e-3)
    assert nz == pytest.approx(6378.137, rel=1e-3)


def test_compute_great_circle_route() -> None:
    # London (51.5074, -0.1278) to New York (40.7128, -74.0060)
    route = planetary_engine.compute_great_circle_route(
        lat1=51.5074,
        lon1=-0.1278,
        lat2=40.7128,
        lon2=-74.0060,
        body_name="earth",
    )
    assert isinstance(route, GeodesicRoute)
    # London to New York is ~5570 km
    assert 5500.0 < route.surface_distance_km < 5650.0
    # Bearing should point West-North-West (~288 deg)
    assert 280.0 < route.initial_bearing_deg < 295.0

    # Same location distance is 0 km
    zero_route = planetary_engine.compute_great_circle_route(0.0, 0.0, 0.0, 0.0)
    assert zero_route.surface_distance_km == 0.0
