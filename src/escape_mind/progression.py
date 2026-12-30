"""Difficulté adaptative : le niveau suit les réussites du joueur.

Deux victoires de suite font monter d'un niveau, deux défaites de suite en font descendre. Une
partie isolée ne change donc rien : gagner ou perdre une fois peut n'être que de la chance.
"""

from dataclasses import dataclass

from escape_mind.core.enums import LEVELS, Difficulty

STREAK = 2


@dataclass(slots=True)
class AdaptiveDifficulty:
    level: Difficulty = LEVELS[0]
    #: Série en cours : positive pour des victoires, négative pour des défaites.
    streak: int = 0

    def record(self, victory: bool) -> int:
        """Prend en compte une partie terminée. Renvoie -1, 0 ou +1 : le changement de niveau."""
        step = 1 if victory else -1
        self.streak = self.streak + step if self.streak * step > 0 else step
        index = LEVELS.index(self.level) + step
        if abs(self.streak) < STREAK or not 0 <= index < len(LEVELS):
            return 0
        self.level, self.streak = LEVELS[index], 0
        return step
