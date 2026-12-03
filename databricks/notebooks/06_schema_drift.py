# Databricks notebook source
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd().parent / "src"))
from runtime import execute_task
from observation import compare_schema

execute_task(spark, dbutils, "schema_check", compare_schema)
