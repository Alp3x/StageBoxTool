from stagebox.core.similarity import Similarity


def test_builtin_aliases():
    s = Similarity()
    assert s.score("Kick", "BD") == 1.0
    assert s.score("Gtr L", "Guitar Left") == 1.0
    assert s.score("Kick In", "Kick Out") == 0.5
    assert s.score("Vox 1", "Vox 2") == 0.5


def test_user_aliases_extend_builtin_groups():
    # a user line that shares a word with a built-in group joins that group instead of replacing it
    s = Similarity("bd, kick drum, bass drum, bumbo")
    assert s.score("Kick", "BD") == 1.0
    assert s.score("Bumbo", "Kick") == 1.0
    assert s.score("Bass Drum", "Kick") == 1.0


def test_new_user_group():
    s = Similarity("leslie, rotary")
    assert s.score("Leslie Top", "Rotary Top") == 1.0
