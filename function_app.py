# Main Azure Functions app with HTTP and Timer triggers

import azure.functions as func
import logging
import os
from utils.irail_client import IRailClient
from utils.db_client import DatabaseClient

app = func.FunctionApp()

@app.function_name(name="fetch_train_data")
@app.schedule(schedule="0 */15 * * * *", arg_name="timer", run_on_startup=True, use_monitor=True)
def fetch_train_data(timer: func.TimerRequest) -> None:
    """
    Timer trigger that fetches train schedule data from iRail API every 15 minutes
    and stores it in Azure SQL Database.
    """
    logging.info('🔄 Timer Trigger started to fetch iRail data')

    try:
        # Initialize clients
        irail_client = IRailClient()
        db_client = DatabaseClient()

        # Ensure database tables exist
        db_client.create_tables_if_not_exist()

        # Fetch schedules for Brussels-Central (departures)
        station = "Brussels-Central"
        logging.info(f"📡 Fetching schedules for {station}")
        
        schedules = irail_client.get_schedules(
            station=station,
            direction="departure",
            lang="en",
            alerts=False
        )

        if not schedules:
            logging.warning("⚠️ No schedules found.")
            return

        logging.info(f"📦 Fetched {len(schedules)} schedule entries")
        
        # Insert schedules into database (clears old data first)
        db_client.insert_schedules(schedules, clear_old_data=True)

        logging.info(f"✅ Successfully processed {len(schedules)} train schedules")

    except Exception as e:
        logging.error(f"❌ Error occurred: {e}", exc_info=True)


@app.function_name(name="get_train_schedules")
@app.route(route="schedules", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def get_train_schedules(req: func.HttpRequest) -> func.HttpResponse:
    """
    HTTP GET endpoint to retrieve train schedules from the database.
    Query parameters:
    - limit: Number of records to return (default: 50, max: 100)
    """
    logging.info('📡 HTTP trigger: Get train schedules')

    try:
        # Get limit from query parameters
        limit = req.params.get('limit', '50')
        try:
            limit = int(limit)
            limit = min(max(limit, 1), 100)  # Clamp between 1 and 100
        except ValueError:
            limit = 50

        # Initialize database client and fetch schedules
        db_client = DatabaseClient()
        schedules = db_client.get_latest_schedules(limit=limit)

        if not schedules:
            return func.HttpResponse(
                body='{"message": "No schedules found"}',
                mimetype="application/json",
                status_code=200
            )

        # Convert datetime objects to strings for JSON serialization
        import json
        from datetime import datetime
        
        def datetime_converter(obj):
            if isinstance(obj, datetime):
                return obj.isoformat()
            raise TypeError(f"Type {type(obj)} not serializable")

        response_body = json.dumps({
            "count": len(schedules),
            "schedules": schedules
        }, default=datetime_converter)

        logging.info(f"✅ Returning {len(schedules)} schedules")

        return func.HttpResponse(
            body=response_body,
            mimetype="application/json",
            status_code=200
        )

    except Exception as e:
        logging.error(f"❌ Error retrieving schedules: {e}", exc_info=True)
        return func.HttpResponse(
            body='{"error": "Internal server error"}',
            mimetype="application/json",
            status_code=500
        )
