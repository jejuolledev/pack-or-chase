/// Hourly weather that the app read (mock container, weather.gov, or the recorded file).
Class PackList.Data.WeatherHour Extends %Persistent
{

Property hourStart As %TimeStamp [ Required ];

Property tempF As %Numeric(SCALE = 2);

Property dewPointF As %Numeric(SCALE = 2);

Property outdoorRH As %Numeric(SCALE = 2);

/// mock, live or recorded
Property source As %String(MAXLEN = 20);

Index HourIdx On (source, hourStart);

}
