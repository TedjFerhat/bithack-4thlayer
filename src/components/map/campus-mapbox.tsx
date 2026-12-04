"use client";

import { useEffect, useRef } from "react";
import mapboxgl from "mapbox-gl";
import "mapbox-gl/dist/mapbox-gl.css";
import {
  BLOC_MAP_ANCHORS,
  CAMPUS_CAMERA,
  type BuildingAnchorCode,
} from "@/config/campus-map";
import type { PropertyUnitOut, RoomOut } from "@/lib/api";
import type { Locale } from "@/lib/i18n";
import type { ThemeMode } from "@/lib/theme";

interface CampusMapboxProps {
  theme: ThemeMode;
  locale: Locale;
  buildings: PropertyUnitOut[];
  rooms: RoomOut[];
  selectedBlocCode: BuildingAnchorCode | null;
  onSelectBloc: (code: BuildingAnchorCode) => void;
  missingTokenMessage: string;
  fullBleed?: boolean;
}

function add3DBuildingsLayer(map: mapboxgl.Map, theme: ThemeMode) {
  if (map.getLayer("ubma-3d-buildings")) return;
  const layers = map.getStyle()?.layers;
  const labelLayerId = layers?.find(
    (layer) =>
      layer.type === "symbol" &&
      Boolean(
        (layer.layout as Record<string, unknown> | undefined)?.["text-field"],
      ),
  )?.id;

  if (!map.getSource("composite")) return;

  map.addLayer(
    {
      id: "ubma-3d-buildings",
      source: "composite",
      "source-layer": "building",
      filter: ["==", "extrude", "true"],
      type: "fill-extrusion",
      minzoom: 15,
      paint: {
        "fill-extrusion-color": theme === "dark" ? "#1e293b" : "#cbd5e1",
        "fill-extrusion-height": [
          "interpolate",
          ["linear"],
          ["zoom"],
          15,
          0,
          15.05,
          ["get", "height"],
        ],
        "fill-extrusion-base": [
          "interpolate",
          ["linear"],
          ["zoom"],
          15,
          0,
          15.05,
          ["get", "min_height"],
        ],
        "fill-extrusion-opacity": 0.78,
      },
    },
    labelLayerId,
  );
}

export function CampusMapbox({
  theme,
  locale,
  buildings,
  rooms,
  selectedBlocCode,
  onSelectBloc,
  missingTokenMessage,
  fullBleed = false,
}: CampusMapboxProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<mapboxgl.Map | null>(null);
  const markersRef = useRef<mapboxgl.Marker[]>([]);
  const onSelectBlocRef = useRef(onSelectBloc);
  const token = process.env.NEXT_PUBLIC_MAPBOX_TOKEN ?? "";

  useEffect(() => {
    onSelectBlocRef.current = onSelectBloc;
  }, [onSelectBloc]);

  useEffect(() => {
    if (!token || !containerRef.current) return;
    mapboxgl.accessToken = token;

    const map = new mapboxgl.Map({
      container: containerRef.current,
      style: "mapbox://styles/mapbox/standard",
      config: {
        basemap: {
          lightPreset: theme === "dark" ? "dusk" : "day",
          show3dObjects: true,
          showPointOfInterestLabels: false,
        },
      },
      center: CAMPUS_CAMERA.center,
      zoom: CAMPUS_CAMERA.zoom,
      pitch: CAMPUS_CAMERA.pitch,
      bearing: CAMPUS_CAMERA.bearing,
      antialias: true,
      performanceMetricsCollection: false,
    });

    map.addControl(
      new mapboxgl.NavigationControl({ visualizePitch: true }),
      "bottom-right",
    );

    let fallbackApplied = false;

    map.on("style.load", () => {
      if (fallbackApplied) {
        add3DBuildingsLayer(map, theme);
        return;
      }
      try {
        map.setConfigProperty(
          "basemap",
          "lightPreset",
          theme === "dark" ? "dusk" : "day",
        );
        map.setConfigProperty("basemap", "show3dObjects", true);
        map.setConfigProperty("basemap", "showPointOfInterestLabels", false);
      } catch {
        fallbackApplied = true;
        map.setStyle(
          theme === "dark"
            ? "mapbox://styles/mapbox/dark-v11"
            : "mapbox://styles/mapbox/streets-v12",
        );
      }
    });

    map.on("error", () => {
      if (!fallbackApplied && !map.getSource("composite")) {
        fallbackApplied = true;
        map.setStyle(
          theme === "dark"
            ? "mapbox://styles/mapbox/dark-v11"
            : "mapbox://styles/mapbox/streets-v12",
        );
      }
    });

    mapRef.current = map;

    return () => {
      for (const m of markersRef.current) {
        m.remove();
      }
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, [token, theme]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (selectedBlocCode) {
      const anchor = BLOC_MAP_ANCHORS.find((b) => b.code === selectedBlocCode);
      if (anchor) {
        map.flyTo({
          center: anchor.coordinates,
          zoom: anchor.flyToZoom,
          pitch: 52,
          bearing: -18,
          duration: 900,
          essential: true,
        });
      }
    } else {
      map.flyTo({
        center: CAMPUS_CAMERA.center,
        zoom: CAMPUS_CAMERA.zoom,
        pitch: CAMPUS_CAMERA.pitch,
        bearing: CAMPUS_CAMERA.bearing,
        duration: 850,
        essential: true,
      });
    }
  }, [selectedBlocCode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    for (const m of markersRef.current) {
      m.remove();
    }
    markersRef.current = [];

    for (const anchor of BLOC_MAP_ANCHORS) {
      const unit = buildings.find((b) => b.code === anchor.code);
      const blocRooms = unit
        ? rooms.filter((r) => r.building_id === unit.id)
        : [];
      const availableCount = blocRooms.filter(
        (r) => r.status === "disponible",
      ).length;
      const maintCount = blocRooms.filter(
        (r) => r.status === "maintenance",
      ).length;
      const isSelected = selectedBlocCode === anchor.code;
      const isDepartment = anchor.code.startsWith("DEPT-");

      const displayName =
        locale === "ar"
          ? anchor.nameAr
          : locale === "en"
            ? anchor.nameEn
            : anchor.name;

      const rootEl = document.createElement("button");
      rootEl.type = "button";
      rootEl.setAttribute("aria-label", displayName);
      rootEl.className =
        "group relative flex flex-col items-center gap-1 focus:outline-none";

      const dotEl = document.createElement("span");
      if (isSelected) {
        dotEl.className =
          "h-4 w-4 rounded-full border-2 border-white bg-[#10b981] shadow-[0_0_0_6px_rgba(16,185,129,0.28)]";
      } else if (isDepartment) {
        dotEl.className =
          "h-3.5 w-3.5 rounded-full border-2 border-white bg-[#0b4f8a] shadow-[0_0_0_4px_rgba(56,139,253,0.24)] transition";
      } else {
        dotEl.className =
          "h-3.5 w-3.5 rounded-full border-2 border-white bg-[#0e8a4e] shadow-[0_0_0_4px_rgba(14,138,78,0.22)] transition";
      }

      const cardEl = document.createElement("div");
      cardEl.className = isSelected
        ? "lg-modal flex items-center gap-2 rounded-xl border border-[#10b981] px-3 py-1.5 text-start shadow-xl"
        : "lg-panel flex items-center gap-2 rounded-xl px-2.5 py-1.5 text-start shadow-lg transition group-hover:border-[#10b981]";

      const titleEl = document.createElement("span");
      titleEl.className =
        "font-mono text-xs font-bold tracking-tight text-[var(--text-primary)] whitespace-nowrap";
      titleEl.textContent = displayName;

      const statsEl = document.createElement("span");
      statsEl.className = isDepartment
        ? "tabular-nums rounded-md bg-[var(--ubma-blue-soft)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--ubma-blue)]"
        : "tabular-nums rounded-md bg-[var(--ubma-emerald-soft)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--ubma-emerald)]";
      statsEl.textContent = `${availableCount}/${blocRooms.length}`;

      cardEl.appendChild(titleEl);
      cardEl.appendChild(statsEl);

      if (maintCount > 0) {
        const maintEl = document.createElement("span");
        maintEl.className =
          "tabular-nums rounded-md bg-[var(--ubma-crimson-soft)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--ubma-crimson)]";
        maintEl.textContent = `${maintCount}M`;
        cardEl.appendChild(maintEl);
      }

      rootEl.appendChild(cardEl);
      rootEl.appendChild(dotEl);
      rootEl.addEventListener("click", () => {
        onSelectBlocRef.current(anchor.code);
      });

      const marker = new mapboxgl.Marker({
        element: rootEl,
        anchor: anchor.markerAnchor,
        offset: anchor.markerOffset,
      })
        .setLngLat(anchor.coordinates)
        .addTo(map);

      markersRef.current.push(marker);
    }
  }, [buildings, rooms, selectedBlocCode, locale]);

  if (!token) {
    return (
      <div className="lg-panel flex h-full min-h-[520px] items-center justify-center rounded-3xl p-8 text-center text-sm text-[var(--ubma-crimson)]">
        {missingTokenMessage}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={
        fullBleed
          ? "relative z-0 h-full w-full overflow-hidden"
          : "relative z-0 h-full min-h-[540px] w-full overflow-hidden rounded-3xl border border-[var(--glass-border-subtle)]"
      }
    />
  );
}
