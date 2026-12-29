"""
Yeast viability calculator.

Calculates yeast viability based on various factors including:
- Yeast form (dry, liquid, slant)
- Age since manufacture
- Storage temperature
- Generation number
"""

from datetime import datetime
from typing import Optional
from Database.timestamps import utc_now


class YeastViabilityCalculator:
    """
    Calculate yeast viability based on age, storage conditions, and form.

    Based on common brewing practices:
    - Dry yeast: ~3 years shelf life, very stable
    - Liquid yeast: loses about a fifth of its living cells a month in the fridge
    - Slants/cultures: ~2 years shelf life with proper storage
    - Each generation loses ~10-15% viability
    """

    # Viability decay rates: percent of the fresh pack lost per month
    DECAY_RATE_DRY = 0.5  # Very slow decay for dry yeast
    # The common rule for a vial or pouch (Zainasheff, Wyeast): about 20 % a month.
    DECAY_RATE_LIQUID = 20.0
    DECAY_RATE_SLANT = 1.0  # Moderate decay for slants
    DECAY_RATE_CULTURE = 1.5  # Slightly faster for cultures

    # Age alone never counts a pack as quite dead: some cells outlive the straight line.
    LEAST_LIVING_SHARE = 0.2

    # Temperature adjustment factor (multiplier per degree above 4°C)
    TEMP_MULTIPLIER = 0.15

    # Generation viability loss
    GENERATION_LOSS_PERCENT = 12.0  # Loss per generation

    @classmethod
    def calculate_viability(
        cls,
        yeast_form: str,
        manufacture_date: Optional[datetime] = None,
        expiry_date: Optional[datetime] = None,
        current_date: Optional[datetime] = None,
        initial_viability: float = 100.0,
        storage_temperature: Optional[float] = None,
        generation: int = 0,
    ) -> dict:
        """
        Calculate current yeast viability.

        Args:
            yeast_form: Form of yeast (Dry, Liquid, Slant, Culture)
            manufacture_date: Date of manufacture/packaging
            expiry_date: Expiry date
            current_date: Date to calculate viability for (default: today)
            initial_viability: Initial viability percentage (default: 100)
            storage_temperature: Storage temperature in Celsius (default: 4°C)
            generation: Generation number (0 for commercial, >0 for harvested)

        Returns:
            Dictionary with viability calculation results
        """
        if current_date is None:
            current_date = utc_now()

        if storage_temperature is None:
            storage_temperature = 4.0  # Assume refrigeration

        # Calculate age-based viability
        viability = initial_viability
        days_since_manufacture = None
        days_until_expiry = None

        if manufacture_date:
            days_since_manufacture = (
                current_date.date() - manufacture_date.date()
            ).days
            months_old = days_since_manufacture / 30.0

            viability *= cls.living_share(yeast_form, months_old, storage_temperature)

        if expiry_date:
            days_until_expiry = (expiry_date.date() - current_date.date()).days

        # Apply generation loss
        if generation > 0:
            generation_loss = generation * cls.GENERATION_LOSS_PERCENT
            viability -= generation_loss

        # Ensure viability stays within bounds
        viability = max(0.0, min(100.0, viability))

        # Calculate cell loss
        cell_loss_percent = initial_viability - viability

        # Determine status and recommendation
        status = cls._determine_status(viability)
        recommendation = cls._get_recommendation(viability, generation)

        return {
            "current_viability": round(viability, 1),
            "days_since_manufacture": days_since_manufacture,
            "days_until_expiry": days_until_expiry,
            "viability_status": status,
            "recommendation": recommendation,
            "estimated_cell_loss_percent": round(cell_loss_percent, 1),
        }

    @classmethod
    def living_share(
        cls, yeast_form: str, age_months: float, storage_temperature: float = 4.0
    ) -> float:
        """
        The share (0 to 1) of a pack that is still alive at this age.

        The one answer to it: the yeast calculator
        (``brewing_calculations.calculate_yeast_starter``) asks it too.
        """
        loss_a_month = cls._get_decay_rate(yeast_form) / 100.0
        loss_a_month *= cls._calculate_temp_adjustment(storage_temperature)
        return min(1.0, max(cls.LEAST_LIVING_SHARE, 1.0 - age_months * loss_a_month))

    @classmethod
    def _get_decay_rate(cls, yeast_form: str) -> float:
        """Get base decay rate for yeast form"""
        form_upper = yeast_form.upper()

        if "DRY" in form_upper:
            return cls.DECAY_RATE_DRY
        elif "LIQUID" in form_upper:
            return cls.DECAY_RATE_LIQUID
        elif "SLANT" in form_upper:
            return cls.DECAY_RATE_SLANT
        elif "CULTURE" in form_upper:
            return cls.DECAY_RATE_CULTURE
        else:
            return cls.DECAY_RATE_LIQUID  # Default to liquid

    @classmethod
    def _calculate_temp_adjustment(cls, temp_celsius: float) -> float:
        """
        Calculate temperature adjustment multiplier.

        Ideal storage is 4°C. Higher temperatures increase decay rate.
        """
        if temp_celsius <= 4.0:
            return 1.0

        # Each degree above 4°C increases decay by TEMP_MULTIPLIER
        temp_diff = temp_celsius - 4.0
        multiplier = 1.0 + (temp_diff * cls.TEMP_MULTIPLIER)
        return multiplier

    @classmethod
    def _determine_status(cls, viability: float) -> str:
        """Determine viability status category"""
        if viability >= 95:
            return "excellent"
        elif viability >= 85:
            return "good"
        elif viability >= 70:
            return "fair"
        elif viability >= 50:
            return "poor"
        else:
            return "expired"

    @classmethod
    def _get_recommendation(cls, viability: float, generation: int) -> str:
        """Get usage recommendation based on viability"""
        if viability >= 95:
            return "Excellent for direct pitching"
        elif viability >= 85:
            return "Good for direct pitching, starter recommended for high gravity"
        elif viability >= 70:
            return "Starter strongly recommended"
        elif viability >= 50:
            return "Large starter required, consider using fresh yeast"
        else:
            return "Not recommended for use, viability too low"
