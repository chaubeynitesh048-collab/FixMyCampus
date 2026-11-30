import { describe, it, expect, beforeAll } from 'vitest';
import {
  initializeAiEngine,
  isEngineReady,
  analyzeComplaint,
  chatWithAI,
  getEngineInfo,
} from '../utils/localAiEngine';

describe('Local AI Engine Tests', () => {
  beforeAll(async () => {
    await initializeAiEngine();
  });

  it('initializes successfully and reports ready status', () => {
    expect(isEngineReady()).toBe(true);
    const info = getEngineInfo();
    expect(info.ready).toBe(true);
    expect(info.capabilities).toContain('complaint-classification');
  });

  it('correctly categorizes electrical issues with critical urgency', () => {
    const analysis = analyzeComplaint('The ceiling fan is sparking with fire and smoke in Room 204');
    expect(analysis.category).toBe('Electrical');
    expect(analysis.urgency).toBe('Critical');
    expect(analysis.suggestedDepartment).toBe('Electrician');
    expect(analysis.suggestedTitle).toBeTruthy();
  });

  it('correctly categorizes plumbing issues with high urgency', () => {
    const analysis = analyzeComplaint('Water pipe burst and continuous overflow flooding the floor');
    expect(analysis.category).toBe('Plumbing');
    expect(analysis.suggestedDepartment).toBe('Plumber');
    expect(analysis.urgency).toBe('High');
  });

  it('correctly categorizes cleanliness and sanitation issues', () => {
    const analysis = analyzeComplaint('Dustbin is full of dirty garbage and foul odor in washroom');
    expect(analysis.category).toBe('Cleanliness / Sanitation');
    expect(analysis.suggestedDepartment).toBe('Housekeeping');
  });

  it('correctly categorizes Wi-Fi and network downtime', () => {
    const analysis = analyzeComplaint('Wi-Fi router is down and internet is disconnected in Lab 2');
    expect(analysis.category).toBe('Wi-Fi / Internet');
    expect(analysis.suggestedDepartment).toBe('IT Support');
  });

  it('correctly categorizes classroom furniture defects', () => {
    const analysis = analyzeComplaint('Broken desk bench and chair in lecture hall 102');
    expect(analysis.category).toBe('Furniture / Classroom');
    expect(analysis.suggestedDepartment).toBe('Maintenance Head');
  });

  it('answers 48-hour SLA policy questions through chatbot', async () => {
    const res = await chatWithAI('What is the 48 hour SLA escalation rule?');
    expect(res.reply).toContain('48');
    expect(res.reply).toContain('Tier 2');
  });

  it('extracts draft ticket when user explains a problem in chat', async () => {
    const res = await chatWithAI('The water cooler is leaking cold water in Block A 2nd floor');
    expect(res.draftTicket).not.toBeNull();
    expect(res.draftTicket.category).toBe('Plumbing');
    expect(res.draftTicket.suggestedDepartment).toBe('Plumber');
  });
});
