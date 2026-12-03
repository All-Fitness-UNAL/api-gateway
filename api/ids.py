"""Public identifiers: a type prefix plus a random token, exposed as strings."""

import secrets

PUBLIC_ID_LENGTH = 32


def new_public_id(prefix: str) -> str:
    return f'{prefix}_{secrets.token_hex(6)}'


def new_user_id() -> str:
    return new_public_id('u')


def new_routine_id() -> str:
    return new_public_id('r')


def new_diet_id() -> str:
    return new_public_id('d')


def new_exercise_id() -> str:
    return new_public_id('ex')


def new_meal_id() -> str:
    return new_public_id('m')


def new_proposal_id() -> str:
    return new_public_id('p')
