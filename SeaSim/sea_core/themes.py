#!/usr/bin/env python3
"""Open/Closed Registry of Top-Down Coastal Cove & Open-Ocean Biomes."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SeaTheme:
    theme_id: str
    name: str
    subtitle: str
    # Normalized RGB colors (0..1) fed directly to GLSL uniforms
    col_deep: tuple[float, float, float]      # Abyssal deep ocean water
    col_mid: tuple[float, float, float]       # Mid-depth ocean azure / teal
    col_sub: tuple[float, float, float]       # Shallow glowing turquoise / subsurface scatter
    col_foam: tuple[float, float, float]      # Crest sea foam & lacy swash web
    col_spec: tuple[float, float, float]      # Sun/moon specular glint & sky reflection
    foam_bias: float = 0.0                    # Extra foam density (-0.15..+0.20)
    chop_default: float = 0.68                # Default swell turbulence (0.2..1.0)
    biolum: float = 0.0                       # Bioluminescent crest glow strength (0..1)
    sun_dir: tuple[float, float, float] = (-0.42, 0.56, 0.71)
    coast_mode: bool = False                  # True = Top-down beach/surf/boulders/jungle coastline
    land_tint: tuple[float, float, float] = (1.0, 1.0, 1.0)  # Lighting tint for beach, rocks & jungle


class SeaThemeRegistry:
    """Declarative OCP registry for adding ocean & coastline themes cleanly."""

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


# 1. DEFAULT: Tropical Cove — aerial Bali/Philippines beach, sapphire->turquoise surf, golden sand, rocks & jungle
SeaThemeRegistry.register(SeaTheme(
    theme_id="tropical_cove",
    name="Tropical Cove",
    subtitle="Aerial turquoise surf, scalloped beach swash, boulders & jungle cliff",
    col_deep=(0.008, 0.210, 0.440),
    col_mid=(0.010, 0.505, 0.805),
    col_sub=(0.080, 0.805, 0.945),
    col_foam=(0.985, 0.995, 1.000),
    col_spec=(0.880, 0.985, 1.000),
    foam_bias=0.02,
    chop_default=0.70,
    biolum=0.0,
    sun_dir=(-0.48, 0.42, 0.77),
    coast_mode=True,
    land_tint=(1.03, 1.01, 0.97),
))

# 2. Sunset Cove — golden-hour coastal beach with amber wave glints & warm sunset sand
SeaThemeRegistry.register(SeaTheme(
    theme_id="sunset_cove",
    name="Sunset Cove",
    subtitle="Golden-hour coastline, amber ocean surf & warm sunlit sand",
    col_deep=(0.045, 0.115, 0.285),
    col_mid=(0.115, 0.285, 0.455),
    col_sub=(0.385, 0.565, 0.620),
    col_foam=(1.000, 0.915, 0.810),
    col_spec=(1.000, 0.690, 0.360),
    foam_bias=0.01,
    chop_default=0.64,
    biolum=0.0,
    sun_dir=(-0.74, 0.36, 0.56),
    coast_mode=True,
    land_tint=(1.08, 0.84, 0.66),
))

# 3. Bioluminescent Cove — moonlit midnight beach with glowing electric-cyan crashing surf
SeaThemeRegistry.register(SeaTheme(
    theme_id="biolum_cove",
    name="Bioluminescent Cove",
    subtitle="Moonlit midnight beach with electric-cyan glowing surf & swash",
    col_deep=(0.004, 0.028, 0.095),
    col_mid=(0.012, 0.105, 0.245),
    col_sub=(0.035, 0.485, 0.800),
    col_foam=(0.480, 0.985, 1.000),
    col_spec=(0.400, 0.920, 1.000),
    foam_bias=0.02,
    chop_default=0.68,
    biolum=1.0,
    sun_dir=(-0.38, 0.48, 0.79),
    coast_mode=True,
    land_tint=(0.24, 0.30, 0.44),
))

# 4. Deep Pacific — full-screen churning aerial deep-teal open ocean
SeaThemeRegistry.register(SeaTheme(
    theme_id="deep_pacific",
    name="Deep Pacific",
    subtitle="Churning aerial deep-teal open ocean & lacy white surf",
    col_deep=(0.010, 0.185, 0.295),
    col_mid=(0.028, 0.365, 0.485),
    col_sub=(0.120, 0.625, 0.720),
    col_foam=(0.965, 0.990, 1.000),
    col_spec=(0.820, 0.955, 1.000),
    foam_bias=0.02,
    chop_default=0.72,
    biolum=0.0,
    sun_dir=(-0.44, 0.54, 0.72),
    coast_mode=False,
))

# 5. Stormy Atlantic — full-screen heavy dark swells & dense windblown whitecaps
SeaThemeRegistry.register(SeaTheme(
    theme_id="stormy_atlantic",
    name="Stormy Atlantic",
    subtitle="Heavy dark open-sea swells, crashing crests & dense wind foam",
    col_deep=(0.012, 0.068, 0.135),
    col_mid=(0.045, 0.185, 0.275),
    col_sub=(0.150, 0.420, 0.505),
    col_foam=(0.880, 0.935, 0.965),
    col_spec=(0.700, 0.820, 0.920),
    foam_bias=0.14,
    chop_default=0.92,
    biolum=0.0,
    sun_dir=(-0.30, 0.45, 0.84),
    coast_mode=False,
))

# 6. Bioluminescent Open Sea — full-screen midnight glowing ocean
SeaThemeRegistry.register(SeaTheme(
    theme_id="biolum_night",
    name="Bioluminescent Sea",
    subtitle="Open midnight ocean with glowing neon-cyan surf & eddies",
    col_deep=(0.004, 0.024, 0.075),
    col_mid=(0.010, 0.085, 0.190),
    col_sub=(0.030, 0.460, 0.760),
    col_foam=(0.420, 0.980, 1.000),
    col_spec=(0.350, 0.920, 1.000),
    foam_bias=0.02,
    chop_default=0.68,
    biolum=1.0,
    sun_dir=(-0.38, 0.52, 0.76),
    coast_mode=False,
))
