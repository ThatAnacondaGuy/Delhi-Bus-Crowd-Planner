import React from "react";
import { Composition } from "remotion";
import { Backup, TOTAL } from "./Backup";
import { ShotOperator, ShotRider, Thumb } from "./Shots";

export const BackupRoot: React.FC = () => (
  <>
    <Composition id="Backup" component={Backup} durationInFrames={TOTAL} fps={30} width={1920} height={1080} />
    <Composition id="ShotRider" component={ShotRider} durationInFrames={1} fps={30} width={1948} height={960} />
    <Composition id="ShotOperator" component={ShotOperator} durationInFrames={1} fps={30} width={2480} height={800} />
    <Composition id="Thumb" component={Thumb} durationInFrames={1} fps={30} width={1920} height={1080} />
  </>
);
