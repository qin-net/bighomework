def test_x():
    assert x
    with pytest.raises(ValueError), pytest.warns(UserWarning):
        run()
