import { isSimplePolygon, polygonArea, polygonProblem, toNormalised } from "@/lib/geometry";
import type { Point } from "@/lib/types";
import { validateSource } from "@/lib/validation";

const square: Point[] = [
  [0.2, 0.2],
  [0.8, 0.2],
  [0.8, 0.8],
  [0.2, 0.8],
];
const bowtie: Point[] = [
  [0.1, 0.1],
  [0.9, 0.9],
  [0.9, 0.1],
  [0.1, 0.9],
];

describe("zone geometry (mirrors the backend)", () => {
  it("detects self-intersecting outlines", () => {
    expect(isSimplePolygon(square)).toBe(true);
    expect(isSimplePolygon(bowtie)).toBe(false);
  });

  it("computes area", () => {
    expect(polygonArea(square)).toBeCloseTo(0.36);
  });

  it("explains problems in plain language", () => {
    expect(polygonProblem(square.slice(0, 2))).toMatch(/at least 3 points/);
    expect(polygonProblem(bowtie)).toMatch(/crosses itself/);
    expect(polygonProblem([[0.1, 0.1], [0.11, 0.1], [0.1, 0.11]])).toMatch(/too small/);
    expect(polygonProblem(square)).toBeUndefined();
  });

  it("normalises clicks to 0..1 and clamps", () => {
    const rect = { left: 100, top: 50, width: 400, height: 200 } as DOMRect;
    expect(toNormalised(300, 150, rect)).toEqual([0.5, 0.5]);
    expect(toNormalised(900, 0, rect)).toEqual([1, 0]);
  });
});

describe("camera source validation", () => {
  it.each([
    ["rtsp", "rtsp://cam/1", undefined],
    ["rtsp", "http://cam/1", "Must start with rtsp://"],
    ["http", "https://phone:8080/video", undefined],
    ["device", "0", undefined],
    ["device", "abc", "Enter a number from 0 to 15"],
    ["file", "", "Choose a video file"],
  ] as const)("%s %s", (type, uri, expected) => {
    expect(validateSource(type, uri)).toBe(expected);
  });
});
