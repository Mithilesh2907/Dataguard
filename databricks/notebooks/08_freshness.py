# Databricks notebook source
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd().parent / "src"))
from runtime import execute_task
from observation import freshness

execute_task(spark, dbutils, "freshness", freshness)
