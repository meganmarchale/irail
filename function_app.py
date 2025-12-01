# Main Azure Functions app with HTTP and Timer triggers

import azure.functions as func
import logging
import os
from utils.irail_client import IRailClient
from utils.db_client import DatabaseClient

# Initialize the Azure Function App
app = func.FunctionApp()

@app.function_name(name="fetch_train_data")
@app.schedule(schedule="0 */15 * * * *", arg_name="timer", run_on_startup=True, use_monitor=True)
def fetch_train_data(timer: func.TimerRequest) -> None:
    """
    Timer-triggered function that automatically runs every 15 minutes.
    
    This function:
    1. Fetches real-time train departure schedules from the iRail API for Brussels-Central station
    2. Parses and normalizes the data (handles delays, cancellations, timestamps)
    3. Stores the data in Azure SQL Database (train_schedules table)
    
    Schedule: Runs every 15 minutes (at :00, :15, :30, :45 of each hour)
    Also runs once when the Function App starts (run_on_startup=True)
    """
    logging.info('🔄 Timer Trigger started to fetch iRail data')

    try:
        # Initialize the iRail API client (handles HTTP requests to iRail)
        irail_client = IRailClient()
        
        # Initialize the database client (handles SQL database operations)
        db_client = DatabaseClient()

        # Create the train_schedules table if it doesn't exist yet
        # This ensures the database schema is ready before inserting data
        db_client.create_tables_if_not_exist()

        # Define which station to fetch data for
        station = "Brussels-Central"
        logging.info(f"📡 Fetching schedules for {station}")
        
        # Call the iRail API to get departure schedules
        # Returns a list of dictionaries containing train schedule information
        schedules = irail_client.get_schedules(
            station=station,          # Station name to query
            direction="departure",     # Get departures (not arrivals)
            lang="en",                # Response language
            alerts=False              # Don't include service alerts
        )

        # Check if any schedules were returned
        if not schedules:
            logging.warning("⚠️ No schedules found.")
            return

        logging.info(f"📦 Fetched {len(schedules)} schedule entries")
        
        # Save the schedules to the database
        # clear_old_data=True removes all existing records before inserting new ones
        # This keeps the database fresh with only the latest data
        db_client.insert_schedules(schedules, clear_old_data=True)

        logging.info(f"✅ Successfully processed {len(schedules)} train schedules")

    except Exception as e:
        # Log any errors with full stack trace for debugging
        logging.error(f"❌ Error occurred: {e}", exc_info=True)


@app.function_name(name="get_train_schedules")
@app.route(route="schedules", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def get_train_schedules(req: func.HttpRequest) -> func.HttpResponse:
    """
    HTTP GET endpoint to retrieve train schedules from the database.
    
    This function:
    1. Accepts HTTP GET requests at /api/schedules
    2. Queries the Azure SQL Database for stored train schedules
    3. Returns the data as JSON
    
    URL: https://irail.azurewebsites.net/api/schedules
    
    Query Parameters:
    - limit: Number of records to return (default: 50, max: 100)
      Example: /api/schedules?limit=20
    
    Response Format:
    {
        "count": 50,
        "schedules": [
            {
                "train_id": "BE.NMBS.IC538",
                "train_name": "IC538",
                "direction": "departure",
                "departure_station": "Brussels-Central",
                "arrival_station": "Oostende",
                "platform": "5",
                "scheduled_time": "2025-12-01T10:15:00+01:00",
                "actual_time": "2025-12-01T10:18:00+01:00",
                "delay_minutes": 3,
                "canceled": 0,
                "status": "Delayed",
                "last_updated": "2025-12-01T10:00:00"
            },
            ...
        ]
    }
    """
    logging.info('📡 HTTP trigger: Get train schedules')

    try:
        # Extract the 'limit' query parameter from the URL
        # Example: ?limit=20 will get '20' as a string
        limit = req.params.get('limit', '50')
        
        # Convert to integer and validate the range
        try:
            limit = int(limit)
            # Ensure limit is between 1 and 100 (prevents excessive data retrieval)
            limit = min(max(limit, 1), 100)
        except ValueError:
            # If conversion fails (e.g., limit=abc), use default value
            limit = 50

        # Initialize database client to fetch data from SQL
        db_client = DatabaseClient()
        
        # Retrieve schedules from the train_schedules table
        # Ordered by departure station and scheduled time
        schedules = db_client.get_latest_schedules(limit=limit)

        # Handle case where no data is found in the database
        if not schedules:
            return func.HttpResponse(
                body='{"message": "No schedules found"}',
                mimetype="application/json",
                status_code=200
            )

        # Import libraries for JSON serialization
        import json
        from datetime import datetime
        
        # Helper function to convert datetime objects to ISO format strings
        # Required because datetime objects aren't JSON-serializable by default
        def datetime_converter(obj):
            if isinstance(obj, datetime):
                return obj.isoformat()  # Converts to format: "2025-12-01T10:15:00+01:00"
            raise TypeError(f"Type {type(obj)} not serializable")

        # Build the JSON response body with count and schedules
        response_body = json.dumps({
            "count": len(schedules),
            "schedules": schedules
        }, default=datetime_converter)

        logging.info(f"✅ Returning {len(schedules)} schedules")

        # Return successful HTTP response with JSON data
        return func.HttpResponse(
            body=response_body,
            mimetype="application/json",
            status_code=200
        )

    except Exception as e:
        # Log error with full traceback for debugging
        logging.error(f"❌ Error retrieving schedules: {e}", exc_info=True)
        
        # Return error response to client
        return func.HttpResponse(
            body='{"error": "Internal server error"}',
            mimetype="application/json",
            status_code=500
        )
