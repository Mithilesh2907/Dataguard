# Databricks notebook source
from pathlib import Path
import sys

# Workspace Files on modern serverless compute use the notebook directory as CWD.
sys.path.insert(0, str(Path.cwd().parent / "src"))
from runtime import execute_task
from rules import evaluate

execute_task(spark, dbutils, "evaluate", evaluate)
