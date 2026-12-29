"""Grades worked forward: what the remaining exams need for each letter."""
from .engine import drops, gpa, heading, letter, report, standing, targets, what_if
from .model import Category, Course, Item

__version__ = "0.1.0"
__all__ = ["Category", "Course", "Item", "drops", "gpa", "heading", "letter", "report", "standing", "targets",
           "what_if"]
