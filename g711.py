# G.711 A-law kodiranje 16-bitnih PCM uzoraka
# Implementacija bez eksternih biblioteka

def linear_to_alaw(sample):
    """
    Pretvara 16-bitni linearni PCM uzorak
    u 8-bitni G.711 A-law uzorak.

    Ulaz:  -32768 do 32767
    Izlaz: 0 do 255
    """

    # Provjera opsega ulaznog uzorka
    if not -32768 <= sample <= 32767:
        raise ValueError("PCM uzorak je izvan 16-bitnog opsega.")

    # Odredjivanje predznaka i amplitude
    if sample >= 0:
        sign = 0x80
        magnitude = sample
    else:
        sign = 0x00
        magnitude = -sample - 1

    # Odredjivanje segmenta
    segment = 0
    threshold = 0xFF

    while magnitude > threshold and segment < 7:
        segment += 1
        threshold = (threshold << 1) | 1

    # Odredjivanje kvantizacijskog nivoa
    if segment < 2:
        mantissa = (magnitude >> 4) & 0x0F
    else:
        mantissa = (magnitude >> (segment + 3)) & 0x0F

    # Formiranje 8-bitnog A-law uzorka
    alaw = sign | (segment << 4) | mantissa

    # Invertovanje naizmjenicnih bitova
    alaw = alaw ^ 0x55

    return alaw


def encode_alaw(samples):
    """
    Kodira niz 16-bitnih PCM uzoraka
    i vraca niz 8-bitnih A-law bajtova.
    """

    return bytes(linear_to_alaw(sample) for sample in samples)