"""Explicit staged size gate. A malformed setting never increases the limit.
Read at process startup; no user input, no automatic activation.
"""
import os
MiB=1024*1024
LARGE=os.environ.get('INNOVA_DELL_CAPACITY_MIB')=='50'
LIMIT=(50 if LARGE else 1)*MiB
UPLOAD_DEADLINE=240 if LARGE else 30
