"""Constants for the Pluviomètre integration."""

DOMAIN = "pluviometre"

CONF_SOURCE = "source"
CONF_MM_PER_PULSE = "mm_per_pulse"
CONF_DRY_AFTER = "dry_after"
CONF_HISTORY = "history"
CONF_HEAVY_RAIN = "heavy_rain"
CONF_SLOW_PULSES = "slow_pulses"
CONF_FAST_PULSES = "fast_pulses"
CONF_FAST_SECONDS = "fast_seconds"

DEFAULT_NAME = "Pluviomètre"
DEFAULT_MM_PER_PULSE = 0.3
DEFAULT_DRY_AFTER = 30

# Like Home Assistant: a drop is a reset only below this share of the last value.
RESET_BELOW = 0.9
