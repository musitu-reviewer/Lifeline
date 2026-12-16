app_name = "lifeline_hospitality"
app_title = "LIFELINE Hospitality"
app_publisher = "MUSITU"
app_description = "V4 synthetic qualification candidate"
app_license = "Private source candidate; distribution rights review required"
required_apps = ["erpnext"]
scheduler_events = {"cron": {"* * * * *": ["lifeline_hospitality.api.scan_due"]}}
