#!/usr/bin/env python3
"""Open/Closed Registry of Top-Down Ocean Biomes & Atmospheric Lighting Presets."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SeaTheme:
    theme_id: str
    name: str
    subtitle: str
    # Normalized RGB colors (0..1) fed directly to GLSL uniforms
    col_deep: tuple[float, float, float]      # Abyssal wave trough water
    col_mid: tuple[float, float, float]       # Mid-depth sunlit ocean water
    col_sub: tuple[float, float, float]       # Subsurface scattered turquoise under foam
    col_foam: tuple[float, float, float]      # Crest sea foam & lacy bubble web
    col_spec: tuple[float, float, float]      # Sun/moon specular glint & sky reflection
    foam_bias: float = 0.0                    # Extra foam density (-0.15..+0.20)
    chop_default: float = 0.68                # Default swell turbulence (0.2..1.0)
    biolum: float = 0.0                       # Bioluminescent crest glow strength (0..1)
    sun_dir: tuple[float, float, float] = (-0.42, 0.56, 0.71)


class SeaThemeRegistry:
    """Declarative OCP registry for adding ocean themes without modifying renderer or app."""

    _order: list[str] = []
    _themes: dict[str, SeaTheme] = {}

    @classmethod
    def register(cls, theme: SeaTheme) -> SeaTheme:
        if theme.theme_id not in cls._themes:
            cls._order.append(theme.theme_id)
        cls._themes[theme.theme_id] = theme
        return theme

    @classmethod
    def all_themes(cls) -> list[SeaTheme]:
        return [cls._themes[tid] for tid in cls._order]

    @classmethod
    def get(cls, theme_id: str) -> SeaTheme:
        return cls._themes.get(theme_id) or cls._themes[cls._order[0]]


# 1. Default: Deep Pacific — tuned directly to churning aerial deep-teal ocean photography
SeaThemeRegistry.register(SeaTheme(
    theme_id="deep_pacific",
    name="Deep Pacific",
    subtitle="Churning aerial deep-teal ocean & lacy white surf",
    col_deep=(0.010, 0.185, 0.295),
    col_mid=(0.028, 0.365, 0.485),
    col_sub=(0.120, 0.625, 0.720),
    col_foam=(0.965, 0.990, 1.000),
    col_spec=(0.820, 0.955, 1.000),
    foam_bias=0.02,
    chop_default=0.72,
    biolum=0.0,
    sun_dir=(-0.44, 0.54, 0.72),
))

# 2. Stormy Atlantic — heavy dark slate-blue swells & dense windblown foam curtains
SeaThemeRegistry.register(SeaTheme(
    theme_id="stormy_atlantic",
    name="Stormy Atlantic",
    subtitle="Heavy dark swells, crashing crests & dense wind foam",
    col_deep=(0.012, 0.068, 0.135),
    col_mid=(0.045, 0.185, 0.275),
    col_sub=(0.150, 0.420, 0.505),
    col_foam=(0.880, 0.935, 0.965),
    col_spec=(0.700, 0.820, 0.920),
    foam_bias=0.14,
    chop_default=0.92,
    biolum=0.0,
    sun_dir=(-0.30, 0.45, 0.84),
))

# 3. Tropical Lagoon — crystal aquamarine shallows & bright sunlit turquoise crests
SeaThemeRegistry.register(SeaTheme(
    theme_id="tropical_lagoon",
    name="Tropical Lagoon",
    subtitle="Crystal turquoise coral shallows & sunlit reef surf",
    col_deep=(0.015, 0.285, 0.410),
    col_mid=(0.055, 0.575, 0.655),
    col_sub=(0.265, 0.855, 0.845),
    col_foam=(0.965, 0.995, 1.000),
    col_spec=(0.920, 1.000, 0.980),
    foam_bias=-0.04,
    chop_default=0.52,
    biolum=0.0,
    sun_dir=(-0.22, 0.35, 0.91),
))

# 4. Golden Sunset — midnight indigo swells lit by molten sunset gold reflections
SeaThemeRegistry.register(SeaTheme(
    theme_id="golden_sunset",
    name="Golden Sunset",
    subtitle="Indigo swells catching warm sunset gold glints",
    col_deep=(0.032, 0.068, 0.165),
    col_mid=(0.095, 0.195, 0.325),
    col_sub=(0.390, 0.460, 0.520),
    col_foam=(0.995, 0.905, 0.790),
    col_spec=(1.000, 0.680, 0.340),
    foam_bias=0.01,
    chop_default=0.62,
    biolum=0.0,
    sun_dir=(-0.72, 0.42, 0.55),
))

# 5. Bioluminescent Night — midnight sea with electric neon-cyan glowing foam & wakes
SeaThemeRegistry.register(SeaTheme(
    theme_id="biolum_night",
    name="Bioluminescent Night",
    subtitle="Midnight ocean with glowing neon-cyan surf & eddies",
    col_deep=(0.004, 0.024, 0.075),
    col_mid=(0.010, 0.085, 0.190),
    col_sub=(0.030, 0.460, 0.760),
    col_foam=(0.420, 0.980, 1.000),
    col_spec=(0.350, 0.920, 1.000),
    foam_bias=0.02,
    chop_default=0.68,
    biolum=1.0,
    sun_dir=(-0.38, 0.52, 0.76),
))
