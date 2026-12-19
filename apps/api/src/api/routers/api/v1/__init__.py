"""Versioned, signed-in area of the API.

The gateway signs visitors in with their Mistral account and adds a token to every request;
these routes are served only through it.
"""

from fastapi import params

segment = "v1"

dependencies: tuple[params.Depends, ...] = ()
