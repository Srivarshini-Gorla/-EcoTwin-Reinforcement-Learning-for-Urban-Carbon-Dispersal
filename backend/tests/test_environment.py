from app.rl_environment import EcoTwinEnv


def test_environment_reset_and_step():
    environment = EcoTwinEnv(seed=7)
    observation = environment.reset()
    assert observation.shape[0] == environment.observation_size

    next_observation, reward, done, state = environment.step(0)
    assert next_observation.shape[0] == environment.observation_size
    assert isinstance(reward, float)
    assert done is False
    assert state["step"] == 1
