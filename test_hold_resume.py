from hold_resume import CallStateMachine

def test_tok_aktivan_na_cekanju_aktivan():
    """Gotovo kada: poziv prolazi Aktivan -> Na čekanju -> Aktivan"""
    call = CallStateMachine(call_id="101", caller="alice", callee="bob")
    assert call.state == "Aktivan"

    # Stavljanje na čekanje
    response_hold = call.handle_signal("HOLD")
    assert call.state == "Na čekanju"
    assert "200 OK" in response_hold

    # Nastavak poziva
    response_resume = call.handle_signal("RESUME")
    assert call.state == "Aktivan"
    assert "200 OK" in response_resume

def test_prekid_dok_je_na_cekanju():
    """Gotovo kada: završetak radi i iz stanja Na čekanju"""
    call = CallStateMachine(call_id="102", caller="alice", callee="bob")
    assert call.state == "Aktivan"

    # Stavljanje na čekanje
    call.handle_signal("HOLD")
    assert call.state == "Na čekanju"

    # Završetak poziva dok je na čekanju
    response_bye = call.handle_signal("BYE")
    assert call.state == "Završen"
    assert "200 OK" in response_bye