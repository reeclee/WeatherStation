/* =========================================
   COASTAL WEATHER STATION
   Browser prototype
   ========================================= */


// LOCATION CONFIGURATION
const STATION_LOCATION = {
    name: "Rodanthe, NC",
    latitude: 35.58,
    longitude: -75.47
};

// TEST NWS FORECAST CONNECTION

/* =========================================
   NWS FORECAST DATA
   Retrieves and organizes a three-day forecast.
   ========================================= */

let forecastDays = [];
let nwsPointProperties = null;
let currentObservation = null;

async function fetchNwsForecast() {

    try {
        // 1. Find the NWS forecast grid for our location.
        const pointUrl =
            `https://api.weather.gov/points/${STATION_LOCATION.latitude},${STATION_LOCATION.longitude}`;

        const pointResponse = await fetch(pointUrl, {
            headers: {
                "Accept": "application/geo+json"
            }
        });

        if (!pointResponse.ok) {
            throw new Error(`Location lookup failed: ${pointResponse.status}`);
        }

        const pointData = await pointResponse.json();
        const properties = pointData.properties;
        nwsPointProperties = properties;

        console.log("NWS forecast grid:", {
            office: properties.gridId,
            gridX: properties.gridX,
            gridY: properties.gridY
        });

        // 2. Retrieve the forecast periods.
        const forecastResponse = await fetch(properties.forecast, {
            headers: {
                "Accept": "application/geo+json"
            }
        });

        if (!forecastResponse.ok) {
            throw new Error(`Forecast request failed: ${forecastResponse.status}`);
        }

        const forecastData = await forecastResponse.json();
        const periods = forecastData.properties.periods;

        // 3. Organize the periods into three calendar days.
        forecastDays = buildThreeDayForecast(periods);

        console.log("Processed three-day forecast:");
        console.table(forecastDays);

        return forecastDays;

    } catch (error) {
        console.error("Unable to retrieve NWS forecast:", error);
        return [];
    }
}


/* =========================================
   NWS CURRENT OBSERVATIONS
   Retrieves measured conditions from nearby stations.
   ========================================= */

async function fetchCurrentObservations() {
    try {
        // Reuse the NWS point lookup if the forecast has already retrieved it.
        if (!nwsPointProperties) {
            const pointResponse = await fetch(
                `https://api.weather.gov/points/${STATION_LOCATION.latitude},${STATION_LOCATION.longitude}`,
                { headers: { "Accept": "application/geo+json" } }
            );
            if (!pointResponse.ok) {
                throw new Error(`NWS point lookup failed: ${pointResponse.status}`);
            }
            const pointData = await pointResponse.json();
            nwsPointProperties = pointData.properties;
        }

        // Station list is ordered nearest to farthest.
        const stationsResponse = await fetch(nwsPointProperties.observationStations, {
            headers: { "Accept": "application/geo+json" }
        });
        if (!stationsResponse.ok) {
            throw new Error(`Station list failed: ${stationsResponse.status}`);
        }

        const stationsData = await stationsResponse.json();
        const stations = (stationsData.features || []).slice(0, 8);

        // Try up to eight nearby stations until we find a usable latest observation.
        for (const station of stations) {
            const stationId = station.properties.stationIdentifier;
            if (!stationId) continue;

            try {
                const response = await fetch(
                    `https://api.weather.gov/stations/${stationId}/observations/latest`,
                    { headers: { "Accept": "application/geo+json" } }
                );
                if (!response.ok) continue;

                const data = await response.json();
                const obs = data.properties;
                const useful =
                    (obs.temperature?.value !== null && obs.temperature?.value !== undefined) ||
                    (obs.windSpeed?.value !== null && obs.windSpeed?.value !== undefined) ||
                    (obs.relativeHumidity?.value !== null && obs.relativeHumidity?.value !== undefined);
                if (!useful) continue;

                currentObservation = {
                    stationId,
                    stationName: station.properties.name || stationId,
                    timestamp: obs.timestamp,
                    temperatureC: obs.temperature?.value ?? null,
                    windSpeedMps: obs.windSpeed?.value ?? null,
                    windDirectionDegrees: obs.windDirection?.value ?? null,
                    humidity: obs.relativeHumidity?.value ?? null,
                    pressurePa: obs.barometricPressure?.value ?? obs.seaLevelPressure?.value ?? null,
                    condition: obs.textDescription || null
                };
                displayCurrentObservation(currentObservation);
                console.log("Latest NWS observation:", currentObservation);
                return currentObservation;
            } catch (stationError) {
                console.warn(`Observation request failed for ${stationId}:`, stationError);
            }
        }
        throw new Error("No nearby station returned usable observations.");
    } catch (error) {
        console.error("Unable to retrieve current NWS observations:", error);
        document.getElementById("current-observation-condition").textContent =
            "Current observations unavailable";
        document.getElementById("current-observation-time").textContent =
            "Forecast data remains available";
        return null;
    }
}

function celsiusToFahrenheit(value) {
    return value === null || value === undefined ? null : Math.round(value * 9 / 5 + 32);
}

function metersPerSecondToMph(value) {
    return value === null || value === undefined ? null : Math.round(value * 2.23694);
}

function degreesToCompass(degrees) {
    if (degrees === null || degrees === undefined) return "";
    const directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
        "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
    return directions[Math.round(degrees / 22.5) % 16];
}

function formatObservationTime(timestamp) {
    if (!timestamp) return "TIME NOT REPORTED";
    return new Date(timestamp).toLocaleTimeString("en-US", {
        timeZone: "America/New_York", hour: "numeric", minute: "2-digit"
    }).toUpperCase();
}

function displayCurrentObservation(observation) {
    const tempF = celsiusToFahrenheit(observation.temperatureC);
    document.getElementById("current-temperature").textContent =
        tempF === null ? "--°" : `${tempF}°`;
    document.getElementById("current-observation-condition").textContent =
        observation.condition || "Observed conditions";
    document.getElementById("current-observation-time").textContent =
        `OBSERVED ${formatObservationTime(observation.timestamp)}`;

    const windMph = metersPerSecondToMph(observation.windSpeedMps);
    const windDir = degreesToCompass(observation.windDirectionDegrees);
    document.getElementById("wind").textContent =
        windMph === null ? "--" : `${windDir} ${windMph} MPH`.trim();
    
    document.getElementById("humidity").textContent =
        observation.humidity === null || observation.humidity === undefined
            ? "--" : `${Math.round(observation.humidity)}%`;
    // NWS pressure is in Pascals. Convert to inches of mercury.
    document.getElementById("pressure").textContent =
        observation.pressurePa === null || observation.pressurePa === undefined
            ? "--" : `${(observation.pressurePa / 3386.389).toFixed(2)} IN`;
    document.getElementById("weather-updated").textContent =
        `OBSERVED ${formatObservationTime(observation.timestamp)} · NWS`;
}

function startObservationRefresh() {
    // Refresh measured conditions every 15 minutes.
    setInterval(fetchCurrentObservations, 15 * 60 * 1000);
}


/* -----------------------------------------
   DATE HELPERS
   Use Eastern Time because the station is
   located in Rodanthe, North Carolina.
   ----------------------------------------- */

function getEasternDateKey(date) {

    const parts = new Intl.DateTimeFormat("en-US", {
        timeZone: "America/New_York",
        year: "numeric",
        month: "2-digit",
        day: "2-digit"
    }).formatToParts(date);

    const values = {};

    parts.forEach(part => {
        values[part.type] = part.value;
    });

    return `${values.year}-${values.month}-${values.day}`;
}


function addDaysToDateKey(dateKey, days) {

    const [year, month, day] = dateKey.split("-").map(Number);

    const date = new Date(Date.UTC(year, month - 1, day + days));

    return date.toISOString().slice(0, 10);
}


/* -----------------------------------------
   BUILD THREE-DAY FORECAST
   Combines daytime and nighttime periods
   into calendar days.
   ----------------------------------------- */

function buildThreeDayForecast(periods, now = new Date()) {

    const todayKey = getEasternDateKey(now);

    // Group NWS periods by the Eastern calendar
    // date on which each forecast period begins.
    const groupedPeriods = {};

    periods.forEach(period => {

        const dateKey = getEasternDateKey(
            new Date(period.startTime)
        );

        if (!groupedPeriods[dateKey]) {
            groupedPeriods[dateKey] = [];
        }

        groupedPeriods[dateKey].push(period);
    });

    const days = [];

    // Build today, tomorrow, and the following day.
    for (let offset = 0; offset < 3; offset++) {

        const dateKey = addDaysToDateKey(todayKey, offset);
        const dayPeriods = groupedPeriods[dateKey] || [];

        const daytime = dayPeriods.find(period => period.isDaytime);
        const nighttime = dayPeriods.find(period => !period.isDaytime);

        // Find the forecast period currently in effect.
        const activePeriod = dayPeriods.find(period => {

            const start = new Date(period.startTime);
            const end = new Date(period.endTime);

            return now >= start && now < end;
        });

        // For today, prioritize the active period.
        // Otherwise use the daytime forecast.
        const detailPeriod =
            activePeriod || daytime || nighttime;

        if (!detailPeriod) {
            console.warn(`No forecast available for ${dateKey}`);
            continue;
        }

        const day = {
            date: dateKey,
            name: offset === 0
                ? "Today"
                : new Date(`${dateKey}T12:00:00`).toLocaleDateString(
                    "en-US",
                    { weekday: "long", timeZone: "America/New_York" }
                ),

            high: daytime?.temperature ?? null,
            low: nighttime?.temperature ?? null,

            condition: offset === 0
                ? detailPeriod.shortForecast
                : (daytime?.shortForecast || detailPeriod.shortForecast),

            isToday: offset === 0
        };

        // Today's forecast gets additional detail.
        if (offset === 0) {

            day.windDirection = detailPeriod.windDirection;
            day.windSpeed = detailPeriod.windSpeed;

            day.precipitationChance =
                detailPeriod.probabilityOfPrecipitation?.value ?? null;

            day.detailedCondition = detailPeriod.shortForecast;
        }

        days.push(day);
    }

    return days;
}



/* -----------------------------------------
   2. LIGHTHOUSE WEATHER VARIATIONS
   Selects the illustration based on current
   weather conditions.
   ----------------------------------------- */

   const lighthouseImages = {
    standard: "lighthouse.png",
    sunny: "lighthouse_sunny.png",
    partlyCloudy: "lighthouse_partial_clouds.png",
    cloudy: "lighthouse_cloudy.png",
    rain: "lighthouse_rain.png",
    storm: "lighthouse_storm.png",
    windy: "lighthouse_windy.png"
};


function updateLighthouse(condition) {

    const image = document.querySelector(".lighthouse-image");

    if (!image) return;

    const weather = condition.toLowerCase();

    let selectedImage = lighthouseImages.standard;

    if (
        weather.includes("storm") ||
        weather.includes("thunder")
    ) {
        selectedImage = lighthouseImages.storm;

    } else if (
        weather.includes("rain") ||
        weather.includes("shower") ||
        weather.includes("drizzle")
    ) {
        selectedImage = lighthouseImages.rain;

    } else if (
        weather.includes("partly cloudy") ||
        weather.includes("partly sunny") ||
        weather.includes("mostly sunny")
    ) {
        selectedImage = lighthouseImages.partlyCloudy;

    } else if (
        weather.includes("cloud") ||
        weather.includes("overcast")
    ) {
        selectedImage = lighthouseImages.cloudy;

    } else if (
        weather.includes("sun") ||
        weather.includes("clear")
    ) {
        selectedImage = lighthouseImages.sunny;

    } else if (
        weather.includes("wind")
    ) {
        selectedImage = lighthouseImages.windy;
    }

    image.onerror = () => {
        image.onerror = null;
        image.src = lighthouseImages.standard;
    };

    image.src = selectedImage;
}

/* -----------------------------------------
   3. FIELD GUIDE CONTENT

   Images are loaded from your field_guide
   folder. Entries are loaded from entries.json.
   ----------------------------------------- */

   let fieldGuideEntries = [];
   let currentGuideIndex = -1;
   
   
   async function loadFieldGuideEntries() {
   
       try {
           const response = await fetch("field_guide/entries.json");
   
           if (!response.ok) {
               throw new Error(`HTTP error: ${response.status}`);
           }
   
           fieldGuideEntries = await response.json();
   
           console.log(
               `Loaded ${fieldGuideEntries.length} Field Guide entries.`
           );
   
       } catch (error) {
           console.error("Could not load Field Guide entries:", error);
       }
   }


/* -----------------------------------------
   4. SCREEN ROTATION
   ----------------------------------------- */

const ROTATION_INTERVAL_MS = 20000;

// Keep false during normal prototyping.
// Change to true to preview the alert screen.
const DEMO_WARNING = false;

const normalScreens = [
    "screen-local",
    "screen-tides",
    "screen-field-guide"
];

let currentScreenIndex = 0;
let warningActive = DEMO_WARNING;


function showScreen(screenId) {

    document.querySelectorAll(".screen").forEach(screen => {
        screen.classList.remove("active");
    });

    const selectedScreen = document.getElementById(screenId);

    if (selectedScreen) {
        selectedScreen.classList.add("active");
    }
}


function rotateScreens() {

    // An active warning takes priority over normal rotation.
    if (warningActive) {
        showScreen("screen-warning");
        return;
    }

    currentScreenIndex =
        (currentScreenIndex + 1) % normalScreens.length;

    const nextScreen = normalScreens[currentScreenIndex];

    // Load a new Field Guide entry whenever this screen appears.
    if (nextScreen === "screen-field-guide") {
        nextFieldGuideEntry();
    }

    showScreen(nextScreen);
}


function startRotation() {

    showScreen(normalScreens[0]);

    setInterval(rotateScreens, ROTATION_INTERVAL_MS);
}


/* -----------------------------------------
   5. WEATHER SCREEN
   ----------------------------------------- */

function populateWeather() {

    // These values will come from current observations
    // or astronomical calculations in a later stage.

    document.getElementById("humidity").textContent = "--";
    document.getElementById("pressure").textContent = "--";
    document.getElementById("current-temperature").textContent = "--°";
    document.getElementById("current-observation-condition").textContent =
        "Connecting to nearby station";
    document.getElementById("current-observation-time").textContent = "--";

    updateSunriseSunset();

    document.getElementById("weather-updated").textContent =
        "CONNECTING TO NWS";
}


/* -----------------------------------------
   POPULATE THREE-DAY FORECAST
   ----------------------------------------- */

function populateForecast(days) {

    if (!days || days.length === 0) {
        console.warn("No forecast data available.");

        document.getElementById("weather-updated").textContent =
            "NWS FORECAST UNAVAILABLE";

        return;
    }

    // TODAY'S FORECAST
    const today = days[0];

    document.getElementById("forecast-today-name").textContent =
        today.name.toUpperCase();

    document.getElementById("forecast-today-condition").textContent =
        today.condition;

    document.getElementById("forecast-today-high").textContent =
        today.high !== null ? `${today.high}°` : "--";

    document.getElementById("forecast-today-low").textContent =
        today.low !== null ? `${today.low}°` : "--";

    // Wind and precipitation come from the NWS forecast.
    document.getElementById("wind").textContent =
        today.windSpeed !== null && today.windSpeed !== undefined
            ? `${today.windDirection || ""} ${today.windSpeed}`.trim()
            : "--";

    document.getElementById("precipitation").textContent =
        today.precipitationChance !== null
            ? `${today.precipitationChance}%`
            : "--";

    // Update the lighthouse illustration using today's forecast.
    updateLighthouse(today.condition);


    // TOMORROW AND THE FOLLOWING DAY
    for (let index = 1; index < days.length; index++) {

        const day = days[index];
        const number = index + 1;

        document.getElementById(`forecast-day-${number}`)
            .textContent = day.name.toUpperCase();

        document.getElementById(`forecast-high-${number}`)
            .textContent = day.high !== null ? `${day.high}°` : "--";

        document.getElementById(`forecast-low-${number}`)
            .textContent = day.low !== null
                ? `LOW ${day.low}°`
                : "LOW --";

        document.getElementById(`forecast-condition-${number}`)
            .textContent = day.condition;
    }

    document.getElementById("weather-updated").textContent =
        "NWS FORECAST";

    console.log("Forecast display updated.");
}


/* =========================================
   SUNRISE AND SUNSET CALCULATIONS
   Uses location coordinates and solar position math.
   No API key or internet connection required.
   ========================================= */

function getJulianDate(date) {
    return date.getTime() / 86400000 + 2440587.5;
}

function julianDateToDate(julianDate) {
    return new Date((julianDate - 2440587.5) * 86400000);
}

function calculateSunTimes(date, latitude, longitude) {
    // Use the calendar date in the station's Eastern timezone.
    const easternParts = new Intl.DateTimeFormat("en-US", {
        timeZone: "America/New_York",
        year: "numeric", month: "2-digit", day: "2-digit"
    }).formatToParts(date);
    const parts = Object.fromEntries(easternParts.map(part => [part.type, part.value]));
    const utcMidnight = new Date(Date.UTC(Number(parts.year), Number(parts.month) - 1, Number(parts.day)));
    const jd = getJulianDate(utcMidnight);

    // Approximate solar transit for this date and longitude.
    const n = Math.round(jd - 2451545.0009 + longitude / 360);
    const jStar = 2451545.0009 - longitude / 360 + n;
    const meanAnomaly = (357.5291 + 0.98560028 * (jStar - 2451545)) * Math.PI / 180;
    const equationOfCenter =
        1.9148 * Math.sin(meanAnomaly) +
        0.0200 * Math.sin(2 * meanAnomaly) +
        0.0003 * Math.sin(3 * meanAnomaly);
    const eclipticLongitude = (
        180 + 102.9372 +
        (357.5291 + 0.98560028 * (jStar - 2451545)) +
        equationOfCenter
    ) * Math.PI / 180;

    const solarTransit = jStar +
        0.0053 * Math.sin(meanAnomaly) -
        0.0069 * Math.sin(2 * eclipticLongitude);

    const declination = Math.asin(
        Math.sin(eclipticLongitude) * Math.sin(23.4397 * Math.PI / 180)
    );
    const latitudeRadians = latitude * Math.PI / 180;
    // -0.833 degrees accounts approximately for the sun's radius and refraction.
    const solarAltitude = -0.833 * Math.PI / 180;
    const hourAngleCos = (
        Math.sin(solarAltitude) -
        Math.sin(latitudeRadians) * Math.sin(declination)
    ) / (Math.cos(latitudeRadians) * Math.cos(declination));

    if (hourAngleCos > 1 || hourAngleCos < -1) {
        return { sunrise: null, sunset: null };
    }

    const hourAngle = Math.acos(hourAngleCos) * 180 / Math.PI;
    const sunriseJulian = solarTransit - hourAngle / 360;
    const sunsetJulian = solarTransit + hourAngle / 360;

    return {
        sunrise: julianDateToDate(sunriseJulian),
        sunset: julianDateToDate(sunsetJulian)
    };
}

function formatSunTime(date) {
    if (!date) return "N/A";
    return date.toLocaleTimeString("en-US", {
        timeZone: "America/New_York",
        hour: "numeric",
        minute: "2-digit"
    });
}

function updateSunriseSunset() {
    const sunTimes = calculateSunTimes(
        new Date(),
        STATION_LOCATION.latitude,
        STATION_LOCATION.longitude
    );
    document.getElementById("sunrise").textContent = formatSunTime(sunTimes.sunrise);
    document.getElementById("sunset").textContent = formatSunTime(sunTimes.sunset);
    console.log("Calculated sunrise/sunset for Rodanthe:", {
        sunrise: sunTimes.sunrise,
        sunset: sunTimes.sunset
    });
}


/* -----------------------------------------
   6. DATE AND MOON PHASE
   ----------------------------------------- */

function updateDate() {

    const now = new Date();

    document.getElementById("current-date").textContent =
        now.toLocaleDateString("en-US", {
            month: "long",
            day: "numeric",
            timeZone: "America/New_York"
        }).toUpperCase();

    document.getElementById("guide-month").textContent =
        now.toLocaleDateString("en-US", {
            month: "long",
            timeZone: "America/New_York"
        }).toUpperCase();
}


function calculateMoonPhase(date = new Date()) {

    // Approximate lunar phase using a known new moon.
    const knownNewMoon = Date.UTC(2000, 0, 6, 18, 14);

    const lunarCycle = 29.530588853;

    const daysSinceNewMoon =
        (date.getTime() - knownNewMoon) / 86400000;

    const age =
        ((daysSinceNewMoon % lunarCycle) + lunarCycle)
        % lunarCycle;

    const phase = age / lunarCycle;

    const illumination =
        Math.round(
            (1 - Math.cos(2 * Math.PI * phase)) / 2 * 100
        );

    let name;
    let symbol;

    if (phase < 0.03 || phase >= 0.97) {
        name = "New Moon";
        symbol = "●";
    } else if (phase < 0.22) {
        name = "Waxing Crescent";
        symbol = "◔";
    } else if (phase < 0.28) {
        name = "First Quarter";
        symbol = "◐";
    } else if (phase < 0.47) {
        name = "Waxing Gibbous";
        symbol = "◕";
    } else if (phase < 0.53) {
        name = "Full Moon";
        symbol = "○";
    } else if (phase < 0.72) {
        name = "Waning Gibbous";
        symbol = "◕";
    } else if (phase < 0.78) {
        name = "Last Quarter";
        symbol = "◑";
    } else {
        name = "Waning Crescent";
        symbol = "◔";
    }

    return {
        name,
        symbol,
        illumination
    };
}


function updateMoonPhase() {

    const moon = calculateMoonPhase();

    document.getElementById("moon-phase").textContent =
        moon.name;

    document.getElementById("moon-symbol").textContent =
        moon.symbol;

    document.getElementById("moon-illumination").textContent =
        `${moon.illumination}% ILLUMINATION`;
}


/* -----------------------------------------
   7. FIELD GUIDE
   ----------------------------------------- */

function displayFieldGuide() {

    if (fieldGuideEntries.length === 0) return;

    const entry = fieldGuideEntries[currentGuideIndex];

    document.getElementById("guide-category").textContent =
        entry.category;

    document.getElementById("guide-title").textContent =
        entry.title;

    document.getElementById("guide-scientific").textContent =
        entry.scientificName;

    document.getElementById("guide-description").textContent =
        entry.description;

    document.getElementById("guide-fact").textContent =
        entry.fact;

    document.getElementById("guide-footer-category").textContent =
        entry.footerCategory;

    document.getElementById("guide-counter").textContent =
        `${String(currentGuideIndex + 1).padStart(2, "0")} / ${String(fieldGuideEntries.length).padStart(2, "0")}`;

    const image = document.getElementById("guide-image");
    const placeholder = document.getElementById("guide-placeholder");

    image.classList.remove("loaded");
    placeholder.style.display = "block";
    
    image.alt = entry.title;
    
    image.onload = () => {
        image.classList.add("loaded");
        placeholder.style.display = "none";
    };
    
    image.onerror = () => {
        image.classList.remove("loaded");
        placeholder.style.display = "block";
    };
    
    image.src = entry.image;
}


function nextFieldGuideEntry() {

    if (fieldGuideEntries.length === 0) {
        return;
    }

    currentGuideIndex =
        (currentGuideIndex + 1) % fieldGuideEntries.length;

    displayFieldGuide();
}


/* -----------------------------------------
   8. WEATHER ALERT
   ----------------------------------------- */

function populateWarning() {

    document.getElementById("warning-title").textContent =
        "SEVERE WEATHER WARNING";

    document.getElementById("warning-description").textContent =
        "This is a demonstration alert. In the finished station, this area will display the official warning and safety guidance from the National Weather Service.";

    document.getElementById("warning-issued").textContent =
        "DEMO";

    document.getElementById("warning-expires").textContent =
        "DEMO";

    document.getElementById("warning-area").textContent =
        "OUTER BANKS";
}


/* -----------------------------------------
   9. INITIALIZE APPLICATION
   ----------------------------------------- */
async function initializeStation() {

    populateWeather();

    updateDate();
    updateSunriseSunset();
    updateMoonPhase();
    populateWarning();

    // Retrieve the live NWS forecast.
    const forecast = await fetchNwsForecast();

    populateForecast(forecast);

    // Load real measured conditions and refresh them every 15 minutes.
    await fetchCurrentObservations();
    startObservationRefresh();

    // Load Field Guide content before starting screen rotation.
    await loadFieldGuideEntries();

    startRotation();
}


document.addEventListener("DOMContentLoaded", initializeStation);