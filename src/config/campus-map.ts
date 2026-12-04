export const CAMPUS_CAMERA = {
  center: [7.718903, 36.813573] as [number, number],
  zoom: 17.2,
  pitch: 45,
  bearing: -15,
};

export type BuildingAnchorCode =
  | "BLOC-H"
  | "BLOC-J"
  | "BLOC-K"
  | "DEPT-INFO"
  | "DEPT-ELEC";

export interface BlocMapAnchor {
  code: BuildingAnchorCode;
  name: string;
  nameAr: string;
  nameEn: string;
  coordinates: [number, number];
  flyToZoom: number;
  markerAnchor: "center" | "bottom";
  markerOffset: [number, number];
}

export const BLOC_MAP_ANCHORS: readonly BlocMapAnchor[] = [
  {
    code: "BLOC-H",
    name: "Bloc H",
    nameAr: "المبنى H",
    nameEn: "Bloc H",
    coordinates: [7.718922, 36.812763],
    flyToZoom: 18.8,
    markerAnchor: "center",
    markerOffset: [0, 0],
  },
  {
    code: "BLOC-J",
    name: "Bloc J",
    nameAr: "المبنى J",
    nameEn: "Bloc J",
    coordinates: [7.719828, 36.813363],
    flyToZoom: 19.0,
    markerAnchor: "center",
    markerOffset: [0, 0],
  },
  {
    code: "BLOC-K",
    name: "Bloc K",
    nameAr: "المبنى K",
    nameEn: "Bloc K",
    coordinates: [7.719516, 36.812838],
    flyToZoom: 19.0,
    markerAnchor: "center",
    markerOffset: [0, 0],
  },
  {
    code: "DEPT-INFO",
    name: "Dép. Informatique",
    nameAr: "قسم الإعلام الآلي",
    nameEn: "CS Dept.",
    coordinates: [7.717828, 36.813913],
    flyToZoom: 18.8,
    markerAnchor: "center",
    markerOffset: [0, 0],
  },
  {
    code: "DEPT-ELEC",
    name: "Dép. Électronique",
    nameAr: "قسم الإلكترونيك",
    nameEn: "Elec. Dept.",
    coordinates: [7.718422, 36.814988],
    flyToZoom: 18.8,
    markerAnchor: "center",
    markerOffset: [0, 0],
  },
] as const;

export const DIPLOMA_PRESETS = [
  "Double Diplomation L2",
  "MIAGE L2",
] as const;
