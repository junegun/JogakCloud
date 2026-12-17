package org.json;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.StringJoiner;

/** Fixture for the boolean flags and nested objects in the simulated remote status. */
public final class JSONObject {
    private final Map<String, Object> fields = new LinkedHashMap<>();

    public JSONObject put(String key, Object value) {
        if (!(value instanceof Boolean || value instanceof JSONObject)) throw new AssertionError();
        fields.put(key, value);
        return this;
    }

    public JSONObject getJSONObject(String key) {
        return (JSONObject) fields.get(key);
    }

    @Override public String toString() {
        StringJoiner result = new StringJoiner(",", "{", "}");
        fields.forEach((key, value) -> result.add("\"" + key + "\":" + value));
        return result.toString();
    }
}
