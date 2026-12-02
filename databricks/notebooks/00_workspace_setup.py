# Databricks notebook source
from pathlib import Path
import sys

# Workspace Files on modern serverless compute use the notebook directory as CWD.
sys.path.insert(0, str(Path.cwd().parent / "src"))
from runtime import Context
from runtime import setup_tables

setup_tables(Context(spark, dbutils, setup=True))
