import React from "react";
import { Composition } from "remotion";
import { BriefExplainer, timeline } from "./BriefExplainer";
import { CastList, castTimeline } from "./CastList";
import props from "../sample-props.json";
import castProps from "../sample-castlist.json";
import { StoryReel, storyTimeline } from "./StoryReel";
import { BriefKallaway } from "./Kallaway";
import { FlowCover, FlowStory, flowFrames } from "./FlowStory";
import flowProps from "../sample-flow.json";
import storyProps from "../sample-story.json";

export const Root: React.FC = () => (
  <>
    <Composition
      id="BriefExplainer"
      component={BriefExplainer as any}
      durationInFrames={timeline(props as any).total}
      calculateMetadata={({ props: p }) => ({ durationInFrames: timeline(p as any).total })}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={props as any}
    />
    <Composition
      id="BriefKallaway"
      component={BriefKallaway as any}
      durationInFrames={timeline(props as any).total}
      calculateMetadata={({ props: p }) => ({ durationInFrames: timeline(p as any).total })}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={props as any}
    />
    <Composition
      id="CastList"
      component={CastList as any}
      durationInFrames={castTimeline(castProps as any).total}
      calculateMetadata={({ props: p }) => ({ durationInFrames: castTimeline(p as any).total })}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={castProps as any}
    />
    <Composition
      id="StoryReel"
      component={StoryReel as any}
      durationInFrames={storyTimeline(storyProps as any).total}
      calculateMetadata={({ props: p }) => ({ durationInFrames: storyTimeline(p as any).total })}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={storyProps as any}
    />
    <Composition
      id="FlowStory"
      component={FlowStory as any}
      durationInFrames={flowFrames(flowProps as any)}
      calculateMetadata={({ props: p }) => ({ durationInFrames: flowFrames(p as any) })}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={flowProps as any}
    />
    <Composition
      id="FlowCover"
      component={FlowCover as any}
      durationInFrames={1}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{ scene: flowProps.scenes[0], line1: "One race", line2: "isn't final", band: "top" } as any}
    />
  </>
);
