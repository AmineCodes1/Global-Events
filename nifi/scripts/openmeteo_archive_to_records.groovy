import groovy.json.JsonOutput
import groovy.json.JsonSlurper
import org.apache.nifi.processor.io.InputStreamCallback
import org.apache.nifi.processor.io.OutputStreamCallback

import java.nio.charset.StandardCharsets

def flowFile = session.get()
if (flowFile == null) {
    return
}

try {
    def payload
    session.read(flowFile, { input ->
        payload = new JsonSlurper().parse(input)
    } as InputStreamCallback)

    def hourly = payload?.hourly
    def times = hourly?.time
    if (!(times instanceof List) || times.isEmpty()) {
        throw new IllegalArgumentException("Open-Meteo response has no hourly time values")
    }

    def fields = [
        temperature_c: hourly.temperature_2m,
        wind_speed_ms: hourly.wind_speed_10m,
        precipitation_mm: hourly.precipitation,
        weather_code: hourly.weather_code
    ]
    fields.each { name, values ->
        if (!(values instanceof List) || values.size() != times.size()) {
            throw new IllegalArgumentException(
                "Open-Meteo hourly field ${name} does not match the time array"
            )
        }
    }

    def attributes = flowFile.getAttributes()
    if (!attributes.location_id || !attributes.latitude || !attributes.longitude) {
        throw new IllegalArgumentException("City location attributes are missing")
    }

    def records = times.indices.collect { index ->
        if (!(times[index] instanceof String)) {
            throw new IllegalArgumentException("Open-Meteo hourly timestamp is not a string")
        }
        [
            location_id: attributes.location_id,
            observed_at_text: times[index],
            city: attributes.city,
            country: attributes.country,
            latitude: attributes.latitude.toDouble(),
            longitude: attributes.longitude.toDouble(),
            temperature_c: fields.temperature_c[index],
            wind_speed_ms: fields.wind_speed_ms[index],
            precipitation_mm: fields.precipitation_mm[index],
            weather_code: fields.weather_code[index]
        ]
    }

    flowFile = session.write(flowFile, { output ->
        output.write(JsonOutput.toJson(records).getBytes(StandardCharsets.UTF_8))
    } as OutputStreamCallback)
    session.transfer(flowFile, REL_SUCCESS)
} catch (Exception exception) {
    log.error("Failed to expand Open-Meteo hourly archive response", exception)
    session.transfer(flowFile, REL_FAILURE)
}
