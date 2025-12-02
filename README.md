# Azure Train Schedules — Live Board System

A serverless Azure Functions service that fetches live train schedules from the iRail API and stores them in an Azure SQL Database. The stored data can be used to power a real-time departure/arrival board.

## Quick overview

This project fetches live arrivals and departures from the iRail API and persists normalized schedule data to Azure SQL. It supports both on-demand updates via an HTTP endpoint and periodic updates using a timer trigger controlled by a cron expression. Multiple stations can be monitored by providing a comma-separated list of station names. The implementation includes basic error handling, logging hooks and is designed for serverless deployment on Azure Functions.

## Features

The service provides periodic updates via a timer trigger (with cron control), on-demand updates through an HTTP endpoint, and support for monitoring multiple stations. It is instrumented for logging and telemetry so you can connect Application Insights or other monitoring tools.

## Architecture

The application runs on Azure and relies on a Function App (for example, `func-train-schedules`), an Azure SQL Database (for example, `sqldb-train-schedules`) and an Azure Storage account required by the Functions runtime. The code exposes two functions: `update_schedules`, which is an HTTP-triggered function used for manual fetches of schedule data, and `update_schedules_timer`, which is a timer-triggered function that performs scheduled automatic updates. The data flow is: iRail API → Azure Function → Azure SQL Database → Live Board Display.

## Project structure

```
train_schedules_belgium/
├── function_app.py          # Main Azure Functions app with HTTP and Timer triggers
├── utils/                   # Utility modules
│   ├── db_client.py         # Database operations and connection management
│   └── irail_client.py      # iRail API client with request handling
├── sql/                     # Database schema
│   └── init_schema.sql      # Table creation script
├── requirements.txt         # Python dependencies
├── host.json                # Function app configuration
└── assets/                  # Documentation screenshots
```

## Database schema (example)

The main table used by the app stores each schedule entry with identifiers, station names, scheduled and actual times, delay and status fields. An example schema is shown below; adapt types and lengths to match your needs and the iRail API fields.

```
CREATE TABLE train_schedules (
    id INT IDENTITY(1,1) PRIMARY KEY,
    train_id NVARCHAR(50) NOT NULL,
    train_name NVARCHAR(50) NOT NULL,
    direction NVARCHAR(10) NOT NULL,
    departure_station NVARCHAR(100) NOT NULL,
    arrival_station NVARCHAR(100) NOT NULL,
    platform NVARCHAR(10) NOT NULL,
    scheduled_time DATETIME NOT NULL,
    actual_time DATETIME NOT NULL,
    delay_minutes INT DEFAULT 0,
    canceled TINYINT DEFAULT 0,
    current_status NVARCHAR(10) NOT NULL,
    last_updated DATETIME DEFAULT GETDATE()
)
```

## Configuration (Environment variables)

Configure the service via environment variables in your Function App settings or `local.settings.json`. The primary variables are `SQL_CONNECTION_STRING` for the Azure SQL connection, `TRAIN_STATIONS` which is a comma-separated list of station names to monitor, and `UPDATE_SCHEDULES_TIMER_CRON` which controls the timer trigger (the default cron expression provided runs every hour). Below is an example JSON snippet showing how these variables might look in your settings file:

```
{
  "SQL_CONNECTION_STRING": "Driver={ODBC Driver 17 for SQL Server};Server=tcp:your-server.database.windows.net,1433;Database=sqldb-train-schedules;Uid=<your-username>;Pwd=<your-password>;Encrypt=y[...]
  "TRAIN_STATIONS": "Brussels-Central,Brussels-North,Brussels-South",
  "UPDATE_SCHEDULES_TIMER_CRON": "0 * * * * *"
}
```

## Deployment

Before deploying, ensure you have an Azure subscription, a Function App and an Azure SQL Database provisioned. For local development, Python 3.12+ is recommended.

You can deploy by zipping the project and using Zip Deploy in the Function App's Deployment Center, or by using the Azure Functions Core Tools. Using the Core Tools, run:

```
func azure functionapp publish func-train-schedules --python
```

from the project root to publish the app.

## API usage

The HTTP endpoint allows manual updates. For example:

```
GET /api/update_schedules?stations=Brussels-Central,Brussels-North
```

If the `stations` query parameter is omitted, the function reads station names from the `TRAIN_STATIONS` environment variable. A successful response contains a message, the list of stations processed, counts for arrivals and departures per station, a total schedules count, and the normalized schedule items, for example:

```
{
  "message": "Schedules updated successfully",
  "stations": ["Brussels-Central", "Brussels-North"],
  "arrival_schedules_counts": [15, 12],
  "departure_schedules_counts": [18, 14],
  "total_schedules": 59,
  "schedules": [...]
}
```

## Monitoring & logging

View function executions and basic logs in the Azure Portal under Functions → Monitor. For detailed telemetry and traces, enable Application Insights. Monitor Azure SQL for connection and query performance with the database’s built-in monitoring tools, and consider configuring alerts for function failures or connectivity issues. Useful CLI commands include:

```
func azure functionapp list-functions func-train-schedules
func azure functionapp logstream func-train-schedules
```

## Troubleshooting (common issues)

If you encounter database connection errors, verify the connection string format, double-check firewall rules and credentials, and confirm that the database allows connections from your Function App. For iRail API timeouts or failures, consult the function logs for error details; adding retries with exponential backoff is recommended for resilience. If the timer function does not trigger, validate the cron expression and ensure the Function App is running. If data does not appear or parsing fails, confirm station names match the iRail API format and inspect logs for parsing exceptions — the `irail_client` parser may need adjustments if the API response structure has changed.

## Local development

To develop locally, install Azure Functions Core Tools and set up a Python virtual environment. After creating and activating the virtual environment, install dependencies from `requirements.txt` and copy `local.settings.json.example` to `local.settings.json`, then update it with your SQL connection string and other settings. Start the runtime locally with:

```
func start
```

The HTTP endpoint will be available at `http://localhost:7071/api/update_schedules`, and the timer function will run according to the configured cron while the Functions host is active.

### Setup

```
npm install -g azure-functions-core-tools@4 --unsafe-perm true
```

Create Python virtual environment:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Configure local settings:

Copy local.settings.json.example to local.settings.json  
Update the SQL connection string with your database credentials

Run locally:

```
func start
```

### Testing

HTTP Function: http://localhost:7071/api/update_schedules  
Timer Function: Will run automatically based on cron schedule when local runtime is active

## Data Flow

iRail API → Azure Function → Azure SQL Database → Live Board Display

```
     ↑              ↑              ↑                    ↑
  Live data    Serverless      Persistent          Real-time
               processing      storage             updates
```

iRail API provides live train schedule data for Belgian railway stations
Azure Function (Timer/HTTP triggers) fetches, processes, and normalizes the data  
Azure SQL Database stores the processed schedules with timestamps and status information  
Live Board Display consumes the stored data to show real-time departure/arrival information

## Troubleshooting 

### Connection issues

1. Database Connection Failures

Verify SQL connection string format
Check firewall rules allow Azure services
Ensure database credentials are correct  

2. iRail API Timeouts

API may be temporarily unavailable
Check logs for specific error messages
Consider implementing retry logic

3. Function Not Triggering

Verify timer trigger cron expression
Check Function App is running (not stopped)
Review consumption plan limits

4. Data Not Updating

Check if clear_old_data() is working correctly
Verify station names match iRail API format (use exact station names)

Monitor for parsing errors in logs
Ensure TRAIN_STATIONS environment variable is properly set
Debug Commands

### Check function status
``` 
func azure functionapp list-functions func-train-schedules
```

### View recent logs
```
func azure functionapp logstream func-train-schedules
