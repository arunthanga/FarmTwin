# How FarmTwin uses FAO Paper 56

A weather report says 5 mm of water could be lost today. Should a farmer apply 5 mm? First check which surface the report describes, how much water the crop can still reach, and whether rain will replenish it. Only then convert a water shortage into pump time.

These notes paraphrase Allen, Pereira, Raes and Smith, [FAO Irrigation and Drainage Paper 56, 1998](https://www.fao.org/4/x0490e/x0490e00.htm#Contents). Each section links to its source. The software choices and examples of operating policy belong to FarmTwin. The original tables remain the reference for local parameter selection.

## 1. Where water goes

[Chapter 1](https://www.fao.org/4/x0490e/x0490e04.htm) follows two paths. Water leaves damp soil directly and also travels through roots and leaves into the air. Together these losses are evapotranspiration, or ET. Exposed soil can dominate just after sowing. As leaves shade the ground, the plant usually accounts for more of the loss.

A depth of 1 mm over 1 m² is 1 litre. Over one hectare it is 10,000 litres. FarmTwin keeps water in millimetres until irrigation.py knows the area and application efficiency. This prevents a common error when comparing a small nursery and a large field.

## 2. A common weather benchmark

[Chapter 2](https://www.fao.org/4/x0490e/x0490e06.htm) uses a hypothetical grass surface with ample water, a height of 0.12 m, reflectance of 0.23 and surface resistance of 70 seconds per metre. This fixed reference makes weather demand comparable across sites. ET₀ describes that reference. A stressed field may lose less.

The Penman–Monteith calculation combines energy available for evaporation with the ability of moving air to take up vapour. fao56.et0_penman_monteith implements the daily grass equation. Changing wind speed to account for a tall crop at this point would distort the reference. FarmTwin adjusts the crop separately.

## 3. Turning station readings into usable inputs

[Chapter 3](https://www.fao.org/4/x0490e/x0490e07.htm) explains why maximum and minimum temperatures matter. The air’s capacity to hold vapour changes nonlinearly with temperature. FarmTwin pairs the warmer temperature with lower relative humidity and the cooler temperature with higher humidity, or accepts a dew point. It converts wind measured above the crop to an equivalent at 2 m.

station.daily estimates available daylight from latitude and date, estimates sunlight from sunshine duration when radiation is missing, then deducts reflected and outgoing energy. Check units before use. A wind reading of 10 km/h at 10 m becomes about 2.08 m/s at 2 m. A cloudy day with long daylight can still have low measured sunshine.

## 4. Choosing a time period and method

[Chapter 4](https://www.fao.org/4/x0490e/x0490e08.htm) shows daily, longer-period and hourly calculations. Heat stored in soil can be small over a whole day and important within an hour. The hourly calculation therefore needs the energy and soil heat for that hour. Adding hourly depths gives a daily depth. Multiplying one hot hour by 24 would exaggerate demand.

Example 18 is the station acceptance check. For the Uccle inputs, FarmTwin obtains net radiation near 13.28 MJ/m² and ET₀ near 3.88 mm/day. The hourly, pan and temperature-range functions are separate tools for comparison. Select the pan factor for its surroundings and check temperature estimates against local observations. The cloud job uses the provider’s daily ET₀.

## 5. Translating weather into crop demand

[Chapter 5](https://www.fao.org/4/x0490e/x0490e0a.htm) separates weather from canopy characteristics. A crop coefficient Kc of 0.8 applied to ET₀ of 5 mm/day gives potential crop use of 4 mm/day under the specified conditions. Crop height, coverage and surface wetness can change that ratio.

Use one coefficient when typical soil evaporation is already included. Choose the dual method when wetting and drying matter and measurements are available. Supplying a combined coefficient as a basal value would count part of the evaporation twice.

## 6. Following the crop through the season

[Chapter 6](https://www.fao.org/4/x0490e/x0490e0b.htm) describes four periods. At first, cover is small. During development the canopy expands. Mid-season has a relatively steady canopy. Late-season behaviour depends on maturation and the harvest condition. An irrigated green harvest and a crop left to dry may have very different end values.

In crop_day.curve the user supplies four durations and three anchors. The first and third periods hold steady. The others interpolate. Day one is sowing day. A shift in planting date moves the curve. The optional wind, minimum humidity and height adjustment applies to eligible anchors. Use observed local dates and avoid adjusting a value that already reflects local climate.

## 7. Tracking the topsoil separately

[Chapter 7](https://www.fao.org/4/x0490e/x0490e0c.htm) splits the coefficient into a crop component Kcb and an evaporation component Ke. After wetting, evaporation can initially proceed at the energy limit. Once the easily evaporated store (REW) is exhausted, drying restricts the rate. At total evaporatable water (TEW), this store has no more to supply.

FarmTwin estimates exposed wet ground from canopy and wetted area. A drip line wets a strip. Rain is assumed to wet the whole surface when credited. The model caps evaporation by energy, exposed area and water left in that layer. Example 31 checks a drying sequence. Evaporation starts around 4.73 mm/day and falls to about 0.09 on day ten. The surface layer overlaps the root zone. Its loss is included once in crop ET.

## 8. When roots struggle to supply water

[Chapter 8](https://www.fao.org/4/x0490e/x0490e0e.htm) relates available water to the gap between field capacity and wilting point, multiplied by rooted depth. With fractions 0.30 and 0.10 over 0.5 m, total available water is 100 mm. At a depletion fraction of 0.4 the stress threshold is 40 mm. That threshold describes a deficit, not the amount remaining.

The dual calculation adjusts the threshold for demand. As the field dries past it, Ks reduces the plant component. A lower estimated loss during stress can indicate a struggling crop. It does not establish that the crop is healthy. Compare potential and adjusted amounts.

FarmTwin credits effective rain, optional upward supply and allocated net irrigation. Excess appears as drainage. Root depth stays fixed during a run. Salinity can restrict uptake even in wet soil. agronomy.py estimates yield effects separately. Salt transport and leaching requirements need specialist assessment.

## 9. Sparse stands and natural vegetation

[Chapter 9](https://www.fao.org/4/x0490e/x0490e0f.htm) considers gaps, missing plants and canopies unlike those used to derive standard values. A half-covered field can still intercept more than half the available energy because tall plants cast shadows. Scaling crop use directly by the planted percentage can give misleading answers.

The dual option accepts mid-season leaf area index (LAI), meaning leaf area per unit of ground. The separate cover_coefficient calculation accepts measured cover and effective shade. Use one estimate for the same canopy. A damaged crop may need an updated survey before either estimate is credible.

## 10. Management changes the balance

[Chapter 10](https://www.fao.org/4/x0490e/x0490e0g.htm) explains how residues, plastic, mixed crops and dry neighbouring land alter losses. Organic material mainly affects the soil component. With half the soil covered, FarmTwin’s approximation reduces that component by a quarter. The plant component remains unchanged.

For adjacent strips the helper weights coefficients by area and height. The FAO mixed-strip example gives about 1.14. In overlapping canopies the same patch of ground cannot be counted twice. The effects of plastic openings, isolated trees and air arriving from dry land need local calibration. The organic rule is unsuitable for these cases.

## 11. Between crops

[Chapter 11](https://www.fao.org/4/x0490e/x0490e0h.htm) treats bare soil, dead residue, live cover and frozen surfaces separately. A harvested bed may still lose water after rain. In fallow mode Kcb is zero and soil evaporation can decline to zero. FarmTwin records the balance and excludes the bed from pump allocation.

A live cover crop needs its own growth assumptions. Residue can be entered as organic cover. Snow and frozen ground involve different processes. Suspend the normal advisory and use a locally validated method in those conditions.

## What the eight annexes add

[Annex 1](https://www.fao.org/4/x0490e/x0490e0i.htm) connects dimensions to decisions. Keep temperature in °C, speed in m/s, pressure in kPa and daily radiation in MJ/m². The conversion of energy to approximate water depth uses 0.408. The planner’s litres conversion is a separate area calculation.

[Annex 2](https://www.fao.org/4/x0490e/x0490e0j.htm) provides numerical checks for weather calculations. FarmTwin computes solar geometry and vapour pressure from functions. Compare a known date and latitude to the tables before trusting a new station interface.

[Annex 3](https://www.fao.org/4/x0490e/x0490e0k.htm) explains physical assumptions behind pressure and humidity calculations. Elevation affects pressure, and temperature changes the slope of the saturation curve. fao56.py computes these values for the site.

[Annex 4](https://www.fao.org/4/x0490e/x0490e0l.htm) discusses gaps and changes in weather records. Pair simultaneous readings from comparable stations. Examine changes of site or instrument before relying on a regression. compare_stations returns a slope, intercept and fit statistic. It never replaces observations automatically.

[Annex 5](https://www.fao.org/4/x0490e/x0490e0m.htm) addresses instrument siting and checks. A stuck humidity reading can look plausible. Review flat periods, sudden changes, clock alignment and solar measurements above the clear-sky estimate. quality.py supplies checks. The station command flags questionable radiation and leaves investigation to the operator.

[Annex 6](https://www.fao.org/4/x0490e/x0490e0n.htm) addresses dry surroundings that distort a station’s temperature and humidity. Compare the difference between minimum temperature and dew point with a wetter reference. The explicit dry-climate estimate uses minimum temperature minus 2 °C. On humid sites the estimate uses the minimum itself. These are flagged estimates. A full station correction needs local evidence.

[Annex 7](https://www.fao.org/4/x0490e/x0490e0o.htm) shows why seedling water use depends on the wetting interval. initial_kc calculates the average over an interval using corrected soil capacities. With 3.5 days, 5 mm/day reference demand, 15 mm total and 6 mm readily evaporated, the coefficient is about 0.75. Choose capacities and wetting intensity before applying this result.

[Annex 8](https://www.fao.org/4/x0490e/x0490e0p.htm) ties the daily calculations together. Copy closing root and surface deficits into the next day, credit only water actually allocated in the simulation and check mass balance. FarmTwin restarts from field inputs for each new forecast. The published growing-root spreadsheet is a more detailed example than the constant-depth planning window.

## How to judge a field trial

Compare forecast rain with the gauge, projected depletion with a calibrated profile and planned volume with a meter. Record skipped or partial runs. Review wet and dry periods separately. A correct reference calculation can coexist with an incorrect emitter flow or crop calendar. The tests in engine/tests/test_fao_guide.py check equations and software behaviour. They cannot establish local crop performance.
