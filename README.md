# Automated Job Catalog Aggregator & Data Quality Pipeline

A reliable data extraction and validation pipeline that turns messy, unstructured external job feeds into clean, structured, and trackable datasets ready for business intelligence, job boards, or market research.

---

## The Business Problem

Businesses that rely on external data feeds (such as job boards, product catalogs, or APIs) frequently face three costly bottlenecks:

- **Dirty & Inconsistent Data:** Raw feeds arrive with broken formatting, inconsistent salary figures, duplicate tags, and metadata clutter that break downstream analytics.
- **Silent Data Corruption:** Invalid or incomplete records slip into databases unnoticed, or get discarded without any audit trail explaining why they failed.
- **Zero Change Visibility:** Overwriting old data makes it impossible to track market trends—such as newly posted roles, removed listings, or updated compensation.

---

## The Solution

This pipeline automates the entire data lifecycle from collection to audit-ready storage:

- **Direct API Extraction:** Fetches live listings directly from the source API with built-in timeout and retry handling for reliable unattended runs.
- **Automated Cleaning & Validation:** Standardizes salaries, dates, locations, and tags while separating valid records from rejected ones—logging the exact rejection reason for full transparency.
- **Time-Series Snapshots & Change Tracking:** Stores every run as an independent snapshot in SQLite, preserving historical state so new, removed, and modified listings can be tracked accurately over time.
- **One-Command Execution:** Runs smoothly from the command line with clear execution logs and instant run summaries.

---

## Visual Proof & Results

### 1. Command-Line Execution & Run Summary
*Shows the pipeline processing a batch and reporting accepted vs. rejected records in seconds.*
![CLI Execution Summary](docs/screenshots/cli-summary.png)

### 2. Clean Structured Database & Rejection Audit Log
*Shows clean normalized records alongside the rejected records table with clear audit reasons.*
![SQLite Snapshots and Audit Trail](docs/screenshots/database-audit.png)

### 3. Automated Quality Assurance (Unit Tests)
*Demonstrates reliability and production-grade testing across all pipeline stages.*
![Automated Test Suite](docs/screenshots/test-results.png)

---

## Quick Start

```powershell
# 1. Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Run the pipeline directly against RemoteOK
python -m catalog_pipeline.cli --db data\catalog.db