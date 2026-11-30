
/* =========================================
   COASTAL WEATHER STATION
   Browser prototype
   ========================================= */


/* -----------------------------------------
   1. DEMONSTRATION DATA
   Replace these values with live API data
   when we begin the data integration stage.
   ----------------------------------------- */

   const weatherData = {
    temperature: 64,
    condition: "Windy",
    windDirection: "NE",
    windSpeed: 12,
    windGusts: 18,
    humidity: 68,
    pressure: 30.12,

    sunrise: "6:48 AM",
    sunset: "4:52 PM",

    forecast: [
        {
            high: 68,
            low: 55,
            condition: "Sunny"
        },
        {
            high: 66,
            low: 54,
            condition: "Cloudy"
        }
    ]
};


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
        weather.includes("storm") ||
        weather.includes("thunder")
    ) {
        selectedImage = lighthouseImages.storm;
    } else if (
        weather.includes("wind")
    ) {
        selectedImage = lighthouseImages.windy;
    }

    // Use the standard image if the selected image fails to load.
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

const ROTATION_INTERVAL_MS = 5000;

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

    document.getElementById("temperature").textContent =
        `${weatherData.temperature}°`;

    document.getElementById("condition").textContent =
        weatherData.condition;
    
    updateLighthouse(weatherData.condition);

    document.getElementById("wind").textContent =
        `${weatherData.windDirection} ${weatherData.windSpeed} MPH`;

    document.getElementById("gusts").textContent =
        `GUSTS ${weatherData.windGusts} MPH`;

    document.getElementById("humidity").textContent =
        `${weatherData.humidity}%`;

    document.getElementById("pressure").textContent =
        `${weatherData.pressure.toFixed(2)} IN`;

    document.getElementById("sunrise").textContent =
        weatherData.sunrise;

    document.getElementById("sunset").textContent =
        weatherData.sunset;

    // Populate the two forecast days.
    weatherData.forecast.forEach((day, index) => {

        const number = index + 1;

        document.getElementById(`forecast-high-${number}`)
            .textContent = `${day.high}°`;

        document.getElementById(`forecast-low-${number}`)
            .textContent = `LOW ${day.low}°`;

        document.getElementById(`forecast-condition-${number}`)
            .textContent = day.condition;

        const forecastDate = new Date();

        forecastDate.setDate(
            forecastDate.getDate() + number
        );

        document.getElementById(`forecast-day-${number}`)
            .textContent = forecastDate
                .toLocaleDateString("en-US", { weekday: "long" })
                .toUpperCase();
    });

    document.getElementById("weather-updated").textContent =
        "DEMONSTRATION DATA";
}


/* -----------------------------------------
   6. DATE AND MOON PHASE
   ----------------------------------------- */

function updateDate() {

    const now = new Date();

    document.getElementById("current-day").textContent =
        now.toLocaleDateString("en-US", {
            weekday: "long"
        }).toUpperCase();

    document.getElementById("current-date").textContent =
        now.toLocaleDateString("en-US", {
            month: "long",
            day: "numeric"
        }).toUpperCase();

    document.getElementById("guide-month").textContent =
        now.toLocaleDateString("en-US", {
            month: "long"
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
    updateMoonPhase();
    populateWarning();

    // Load Field Guide content before starting screen rotation.
    await loadFieldGuideEntries();

    startRotation();
}


document.addEventListener("DOMContentLoaded", initializeStation);