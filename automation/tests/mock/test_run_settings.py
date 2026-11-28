"""실행 설정 로딩과 Import 경로 규칙의 Mock 검증."""

import dataclasses
import importlib.util
import sys

import pytest

from config import settings

# 시험 값(실행값 아님)
VALID_VALUES = {
  "timeoutSeconds": 1.5,
  "compareTargetCount": 2,
  "maxCallCount": 4,
  "maxRetryCount": 0,
  "callIntervalSeconds": 0,
  "allowsExtraCandidateCall": False,
}


def test_importWithoutAutomationPrefix():
  assert settings.__name__ == "config.settings"


def test_hostIsManagedInConfig():
  assert settings.BASE_URL == "https://www.wanted.co.kr"


def test_undecidedSettingsHaveNoDefault():
  """실행값이 확정되기 전에는 어떤 값도 자동 적용되지 않는다."""
  # 실행 중 바뀐 값이 아니라 파일에 선언된 값을 확인하기 위해 별도 모듈로 다시 읽는다.
  spec = importlib.util.spec_from_file_location("declaredSettings", settings.__file__)
  declared = importlib.util.module_from_spec(spec)
  sys.modules[spec.name] = declared
  try:
    spec.loader.exec_module(declared)
  finally:
    del sys.modules[spec.name]
  for runSettings in (settings.RunSettings(), declared.RUN_SETTINGS):
    assert all(value is None for value in dataclasses.asdict(runSettings).values())
  assert settings.findMissingSettingNames(settings.RunSettings()) == list(VALID_VALUES)


def test_completeSettingsAreAccepted():
  runSettings = settings.RunSettings(**VALID_VALUES)
  assert settings.requireLiveSettings(runSettings) is runSettings


@pytest.mark.parametrize("name", VALID_VALUES)
def test_eachSettingIsRequired(name):
  runSettings = settings.RunSettings(**{**VALID_VALUES, name: None})
  with pytest.raises(settings.ConfigurationError, match=f"누락: {name}$"):
    settings.requireLiveSettings(runSettings)


@pytest.mark.parametrize(
  ("name", "value"),
  [
    ("timeoutSeconds", 0),
    ("timeoutSeconds", True),
    ("timeoutSeconds", "1"),
    ("timeoutSeconds", float("nan")),
    ("timeoutSeconds", float("inf")),
    ("compareTargetCount", 0),
    ("compareTargetCount", 1.5),
    ("maxCallCount", 0),
    ("maxRetryCount", -1),
    ("maxRetryCount", False),
    ("callIntervalSeconds", -0.1),
    ("allowsExtraCandidateCall", 0),
    ("allowsExtraCandidateCall", "false"),
  ],
)
def test_invalidSettingIsRejectedByName(name, value):
  runSettings = settings.RunSettings(**{**VALID_VALUES, name: value})
  with pytest.raises(settings.ConfigurationError, match=f"형식 오류: {name}$"):
    settings.requireLiveSettings(runSettings)


def test_settingsAreReadOnly():
  with pytest.raises(dataclasses.FrozenInstanceError):
    settings.RUN_SETTINGS.timeoutSeconds = 1
