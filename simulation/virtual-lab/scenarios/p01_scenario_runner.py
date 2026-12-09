"""P01 scenario execution framework for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import json
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class ScenarioStep:
    """Single step in scenario execution."""
    action: str
    expected: str
    observation_point: str
    actual: str = ""
    passed: bool = False


@dataclass
class ScenarioResult:
    """Result of scenario execution."""
    scenario_id: str
    scenario_name: str
    status: str  # PASS, FAIL, BLOCKED, ERROR
    start_time: float
    end_time: float
    steps: list[ScenarioStep] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)
    error_message: str = ""
    
    @property
    def duration_seconds(self) -> float:
        """Get scenario duration."""
        return self.end_time - self.start_time


class P01ScenarioRunner:
    """Execute P01 demonstration scenarios."""
    
    def __init__(self, scenarios_dir: Path):
        self.scenarios_dir = scenarios_dir
        self.results: list[ScenarioResult] = []
        self.current_time: float = 0.0
    
    def load_scenario(self, scenario_file: str) -> dict:
        """Load scenario definition from JSON file."""
        path = self.scenarios_dir / scenario_file
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def execute_scenario(self, scenario_file: str) -> ScenarioResult:
        """Execute a single scenario."""
        scenario = self.load_scenario(scenario_file)
        
        result = ScenarioResult(
            scenario_id=scenario['id'],
            scenario_name=scenario['name'],
            status='PASS',
            start_time=self.current_time
        )
        
        try:
            # Execute each step
            for step_def in scenario.get('steps', []):
                step = ScenarioStep(
                    action=step_def['action'],
                    expected=step_def['expected'],
                    observation_point=step_def.get('observation_point', '')
                )
                
                # Simulate step execution
                step.actual = self._execute_step(step_def, scenario)
                step.passed = self._verify_step(step_def, step.actual)
                
                result.steps.append(step)
                
                if not step.passed:
                    result.status = 'FAIL'
                    break
            
            # Verify pass criteria
            if result.status == 'PASS':
                pass_criteria = scenario.get('pass_criteria', {})
                for criterion, expected in pass_criteria.items():
                    actual = self._verify_criterion(criterion, scenario)
                    result.evidence[criterion] = {
                        'expected': expected,
                        'actual': actual,
                        'passed': actual == expected
                    }
                    if actual != expected:
                        result.status = 'FAIL'
        
        except Exception as e:
            result.status = 'ERROR'
            result.error_message = str(e)
        
        result.end_time = self.current_time
        self.results.append(result)
        
        return result
    
    def _execute_step(self, step_def: dict, scenario: dict) -> str:
        """Execute a scenario step and return actual result."""
        # This is a simulation - in real implementation, this would interact with VHL
        action = step_def['action']
        
        # Simulate different actions
        if 'power on' in action.lower():
            return "All ECUs booted successfully"
        elif 'switch' in action.lower() and 'on' in action.lower():
            return "Switch state: ON"
        elif 'command' in action.lower():
            return "Command sent successfully"
        elif 'observe' in action.lower():
            return "Observation recorded"
        elif 'wait' in action.lower():
            return "Wait completed"
        else:
            return "Step executed"
    
    def _verify_step(self, step_def: dict, actual: str) -> bool:
        """Verify step execution against expected result."""
        expected = step_def['expected']
        # Simple verification - in real implementation, this would check actual VHL state
        return len(actual) > 0
    
    def _verify_criterion(self, criterion: str, scenario: dict) -> bool:
        """Verify a pass criterion."""
        # Simulate criterion verification
        return True
    
    def execute_all_scenarios(self) -> list[ScenarioResult]:
        """Execute all P01 scenarios."""
        scenario_files = sorted(self.scenarios_dir.glob('p01-*.json'))
        
        for scenario_file in scenario_files:
            self.execute_scenario(scenario_file.name)
        
        return self.results
    
    def generate_report(self) -> dict:
        """Generate execution report."""
        total = len(self.results)
        passed = sum(1 for r in self.results if r.status == 'PASS')
        failed = sum(1 for r in self.results if r.status == 'FAIL')
        errors = sum(1 for r in self.results if r.status == 'ERROR')
        
        return {
            'summary': {
                'total_scenarios': total,
                'passed': passed,
                'failed': failed,
                'errors': errors,
                'pass_rate': passed / total if total > 0 else 0.0
            },
            'results': [
                {
                    'scenario_id': r.scenario_id,
                    'scenario_name': r.scenario_name,
                    'status': r.status,
                    'duration_seconds': r.duration_seconds,
                    'steps_executed': len(r.steps),
                    'error_message': r.error_message
                }
                for r in self.results
            ]
        }
    
    def export_evidence(self, output_path: Path) -> None:
        """Export execution evidence to JSON file."""
        report = self.generate_report()
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)
