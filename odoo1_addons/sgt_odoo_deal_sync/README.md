# SGT Odoo Deal Sync

## Overview

This module synchronizes CRM Deals from Odoo1 to Odoo2.

## Architecture

Odoo1:
http://localhost:8070

Odoo2:
http://localhost:8071

From Docker container Odoo1 to Odoo2:

http://host.docker.internal:8071

## Features

- Automatic synchronization
- Manual synchronization
- Retry failed synchronization
- Scheduled retry
- Duplicate prevention
- Sync status
- Sync count
- Last sync time
- Sync logs
- Connection test
- Partner synchronization
- Batch synchronization
- Configurable remote Odoo

## Installation

Install the module on both Odoo1 and Odoo2.

Odoo1:
sgt_odoo_deal_sync

Odoo2:
sgt_odoo_deal_sync

## Configuration

On Odoo1:

Settings
→ CRM
→ Odoo2 Deal Synchronization

Configure:

Odoo2 URL:
http://host.docker.internal:8071

Database:
sgt_odoo_02

Username:
Odoo2 user

Password:
Odoo2 password

## Workflow

1. Create CRM Deal on Odoo1.
2. Odoo1 creates the Deal on Odoo2.
3. Odoo2 ID is stored on Odoo1.
4. Update Odoo1 Deal.
5. Odoo2 Deal is updated.
6. If synchronization fails, status becomes ERROR.
7. Cron automatically retries failed records.
8. Sync log records every operation.

## Duplicate Prevention

The module uses:

x_odoo1_deal_id

to identify the original Odoo1 Deal.

Therefore repeated synchronization updates the existing Odoo2 Deal instead of creating duplicates.

## Test

Create a CRM Opportunity on Odoo1.

Check:

Odoo1:
odoo2_sync_status = Success

Odoo1:
odoo2_lead_id = Odoo2 CRM Lead ID

Odoo2:
x_odoo1_deal_id = Odoo1 CRM Lead ID